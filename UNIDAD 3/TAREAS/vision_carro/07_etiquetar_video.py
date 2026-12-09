import argparse
import os
import sys

import cv2
import numpy as np

VENTANA = "Etiquetar video"
LADO_PANTALLA = 1280
COLORES = [(0, 0, 255), (0, 200, 0), (255, 0, 0), (0, 200, 255), (255, 0, 255), (255, 255, 0), (0, 128, 255), (128, 0, 255), (0, 255, 128)]


def raton(evento, x, y, flags, estado):
    if evento == cv2.EVENT_LBUTTONDOWN:
        estado["inicio"] = (x, y)
        estado["actual"] = (x, y)
    elif evento == cv2.EVENT_MOUSEMOVE and estado["inicio"]:
        estado["actual"] = (x, y)
    elif evento == cv2.EVENT_LBUTTONUP and estado["inicio"]:
        x0, y0 = estado["inicio"]
        if abs(x - x0) > 3 and abs(y - y0) > 3:
            estado["cajas"].append((min(x0, x), min(y0, y), max(x0, x), max(y0, y), estado["clase"]))
        estado["inicio"] = None


def a_yolo(caja, ancho, alto):
    x1, y1, x2, y2, clase = caja
    x1, x2 = max(0, x1), min(ancho, x2)
    y1, y2 = max(0, y1), min(alto, y2)
    cx = (x1 + x2) / 2 / ancho
    cy = (y1 + y2) / 2 / alto
    w = (x2 - x1) / ancho
    h = (y2 - y1) / alto
    return f"{clase} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}"


def guardar_imagen(ruta, img):
    ok, buf = cv2.imencode(".jpg", img)
    if ok:
        buf.tofile(ruta)


def dibujar(vista, estado, clases, lineas):
    img = vista.copy()
    for x1, y1, x2, y2, c in estado["cajas"]:
        color = COLORES[c % len(COLORES)]
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        cv2.putText(img, clases[c], (x1, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
    if estado["inicio"]:
        cv2.rectangle(img, estado["inicio"], estado["actual"], (255, 255, 255), 1)
    cv2.rectangle(img, (0, 0), (img.shape[1], 26 * len(lineas) + 8), (30, 30, 30), -1)
    for i, texto in enumerate(lineas):
        cv2.putText(img, texto, (8, 22 + 26 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (240, 240, 240), 1, cv2.LINE_AA)
    return img


def etiquetar(vista, estado, clases, info):
    while True:
        lineas = [
            f"{info}   cajas: {len(estado['cajas'])}   clase activa: {clases[estado['clase']]}",
            "arrastra: caja   1-9: clase   z: deshacer   n/espacio: guardar   s: saltar   q: salir",
        ]
        cv2.imshow(VENTANA, dibujar(vista, estado, clases, lineas))
        tecla = cv2.waitKey(20) & 0xFF
        if tecla in (ord("n"), 32):
            return "guardar"
        if tecla == ord("s"):
            return "saltar"
        if tecla == ord("q"):
            return "salir"
        if tecla == ord("z") and estado["cajas"]:
            estado["cajas"].pop()
        if ord("1") <= tecla < ord("1") + len(clases):
            estado["clase"] = tecla - ord("1")


def main():
    ap = argparse.ArgumentParser(description="Etiqueta con cajas los cuadros de un video")
    ap.add_argument("video", help="archivo de video (MP4, MOV, AVI)")
    ap.add_argument("--clases", default="maguey", help="nombres separados por coma (maximo 9)")
    ap.add_argument("--segundos", type=float, default=1.0, help="toma un cuadro cada tantos segundos")
    ap.add_argument("--salida", default="dataset_video", help="carpeta de resultados")
    args = ap.parse_args()

    clases = [c.strip() for c in args.clases.split(",") if c.strip()]
    if not 1 <= len(clases) <= 9:
        sys.exit("Indica entre 1 y 9 clases.")

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        sys.exit(f"No se pudo abrir el video: {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ancho = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    alto = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cada = max(1, round(fps * args.segundos))
    print(f"Video: {os.path.basename(args.video)} | {ancho} x {alto} px | {fps:.2f} fps | {total} cuadros | {total / fps:.1f} s")
    print(f"Se tomara 1 cuadro de cada {cada} (aprox. {max(1, total // cada)} cuadros)")

    carpeta_img = os.path.join(args.salida, "images")
    carpeta_txt = os.path.join(args.salida, "labels")
    os.makedirs(carpeta_img, exist_ok=True)
    os.makedirs(carpeta_txt, exist_ok=True)
    with open(os.path.join(args.salida, "clases.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(clases) + "\n")

    estado = {"cajas": [], "inicio": None, "actual": None, "clase": 0}
    cv2.namedWindow(VENTANA, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(VENTANA, raton, estado)

    base = os.path.splitext(os.path.basename(args.video))[0]
    indice = -1
    guardados = cajas_totales = saltados = 0
    while True:
        if not cap.grab():
            break
        indice += 1
        if indice % cada:
            continue
        ok, cuadro = cap.retrieve()
        if not ok:
            break
        nombre = f"{base}_{indice:06d}"
        ruta_txt = os.path.join(carpeta_txt, nombre + ".txt")
        if os.path.exists(ruta_txt):
            continue

        escala = min(1.0, LADO_PANTALLA / max(cuadro.shape[:2]))
        vista = cv2.resize(cuadro, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
        estado["cajas"] = []
        estado["inicio"] = None
        info = f"cuadro {indice}/{total}   t = {indice / fps:.1f} s"
        accion = etiquetar(vista, estado, clases, info)
        if accion == "salir":
            break
        if accion == "saltar":
            saltados += 1
            continue

        guardar_imagen(os.path.join(carpeta_img, nombre + ".jpg"), cuadro)
        with open(ruta_txt, "w", encoding="utf-8") as f:
            for caja in estado["cajas"]:
                f.write(a_yolo(caja, vista.shape[1], vista.shape[0]) + "\n")
        guardados += 1
        cajas_totales += len(estado["cajas"])

    cap.release()
    cv2.destroyAllWindows()
    print("\n---- Resumen ----")
    print(f"Cuadros guardados : {guardados}")
    print(f"Cuadros saltados  : {saltados}")
    print(f"Cajas dibujadas   : {cajas_totales}")
    print(f"Resultados en     : {args.salida}")


if __name__ == "__main__":
    main()

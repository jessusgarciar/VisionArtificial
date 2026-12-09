import argparse
import csv
import os
import random
import sys

import cv2
import numpy as np

EXTENSIONES = {".jpg", ".jpeg", ".png"}
CLASES_DEFECTO = "vegetacion_sana,vegetacion_seca,suelo,maguey,otro"
VENTANA = "Etiquetado"
LADO_VISTA = 480
CONTEXTO = 5


def listar(rutas):
    archivos = []
    for r in rutas:
        if os.path.isdir(r):
            for nombre in sorted(os.listdir(r)):
                if os.path.splitext(nombre)[1].lower() in EXTENSIONES:
                    archivos.append(os.path.join(r, nombre))
        else:
            archivos.append(r)
    return archivos


def leer(ruta):
    datos = np.fromfile(ruta, dtype=np.uint8)
    img = cv2.imdecode(datos, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"No se pudo leer la imagen: {ruta}")
    return img


def celdas_aleatorias(img, tam, cantidad, semilla, nombre):
    alto, ancho = img.shape[:2]
    celdas = [(c * tam, f * tam) for f in range(alto // tam) for c in range(ancho // tam)]
    random.Random(f"{semilla}-{nombre}").shuffle(celdas)
    return celdas[:cantidad]


def intercalar(listas):
    items = []
    for i in range(max(len(l) for l in listas)):
        for l in listas:
            if i < len(l):
                items.append(l[i])
    return items


def vista(img_pad, x, y, tam):
    margen = tam * (CONTEXTO // 2)
    lado = tam * CONTEXTO
    recorte = img_pad[y : y + lado, x : x + lado]
    escala = LADO_VISTA / lado
    contexto = cv2.resize(recorte, (LADO_VISTA, LADO_VISTA), interpolation=cv2.INTER_AREA)
    p1 = (int(margen * escala), int(margen * escala))
    p2 = (int((margen + tam) * escala), int((margen + tam) * escala))
    cv2.rectangle(contexto, p1, p2, (0, 255, 255), 2)
    parche = recorte[margen : margen + tam, margen : margen + tam]
    zoom = cv2.resize(parche, (LADO_VISTA, LADO_VISTA), interpolation=cv2.INTER_NEAREST)
    return np.hstack([contexto, zoom])


def encabezado(ancho, lineas):
    banda = np.full((30 * len(lineas) + 12, ancho, 3), 30, dtype=np.uint8)
    for i, texto in enumerate(lineas):
        cv2.putText(banda, texto, (10, 28 + 30 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (240, 240, 240), 1, cv2.LINE_AA)
    return banda


def ventana_cerrada():
    try:
        return cv2.getWindowProperty(VENTANA, cv2.WND_PROP_VISIBLE) < 1
    except cv2.error:
        return False


def siguiente(idx, items, etiquetas):
    idx += 1
    while idx < len(items) and items[idx] in etiquetas:
        idx += 1
    return idx


def cargar_csv(ruta):
    etiquetas = {}
    if os.path.exists(ruta):
        with open(ruta, newline="", encoding="utf-8") as f:
            for fila in csv.DictReader(f):
                etiquetas[(fila["foto"], int(fila["x"]), int(fila["y"]))] = fila["clase"]
    return etiquetas


def guardar_csv(ruta, etiquetas, tam):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["foto", "x", "y", "tam", "clase"])
        for (foto, x, y), clase in sorted(etiquetas.items()):
            w.writerow([foto, x, y, tam, clase])


def resumen(etiquetas, clases):
    print("\n---- Resumen ----")
    print(f"Parches etiquetados: {len(etiquetas)}")
    for c in clases:
        n = sum(1 for v in etiquetas.values() if v == c)
        print(f"  {c:<20}{n:>5}")
    fotos = sorted({k[0] for k in etiquetas})
    for foto in fotos:
        n = sum(1 for k in etiquetas if k[0] == foto)
        print(f"  {foto:<30}{n:>5}")


def main():
    ap = argparse.ArgumentParser(description="Etiquetado de parches de fotos de dron")
    ap.add_argument("rutas", nargs="+", help="fotos RGB o una carpeta")
    ap.add_argument("--clases", default=CLASES_DEFECTO, help="nombres separados por coma (maximo 9, sin acentos)")
    ap.add_argument("--tam", type=int, default=64, help="lado del parche en pixeles")
    ap.add_argument("--por-foto", type=int, default=100, help="parches a etiquetar por foto")
    ap.add_argument("--semilla", default="1", help="semilla del muestreo")
    ap.add_argument("--salida", default="etiquetas.csv", help="archivo CSV de resultados")
    args = ap.parse_args()

    clases = [c.strip() for c in args.clases.split(",") if c.strip()]
    if not 2 <= len(clases) <= 9:
        sys.exit("Indica entre 2 y 9 clases.")

    archivos = listar(args.rutas)
    if not archivos:
        sys.exit("No se encontraron fotos.")

    margen = args.tam * (CONTEXTO // 2)
    pads = {}
    listas = []
    for ruta in archivos:
        nombre = os.path.basename(ruta)
        img = leer(ruta)
        pads[nombre] = cv2.copyMakeBorder(img, margen, margen, margen, margen, cv2.BORDER_CONSTANT, value=(128, 128, 128))
        celdas = celdas_aleatorias(img, args.tam, args.por_foto, args.semilla, nombre)
        listas.append([(nombre, x, y) for x, y in celdas])
    items = intercalar(listas)

    etiquetas = cargar_csv(args.salida)
    idx = siguiente(-1, items, etiquetas)
    if etiquetas:
        print(f"Se retomaron {len(etiquetas)} etiquetas de {args.salida}")

    leyenda = "  ".join(f"{i + 1}:{c}" for i, c in enumerate(clases))
    cv2.namedWindow(VENTANA, cv2.WINDOW_AUTOSIZE)

    while idx < len(items):
        foto, x, y = items[idx]
        actual = etiquetas.get(items[idx], "-")
        info = f"{foto}   parche {idx + 1}/{len(items)}   etiquetados: {len(etiquetas)}   actual: {actual}"
        ayuda = "s: saltar   b: regresar   q: guardar y salir"
        cuadro = vista(pads[foto], x, y, args.tam)
        lineas = [info, leyenda, ayuda]
        cv2.imshow(VENTANA, np.vstack([encabezado(cuadro.shape[1], lineas), cuadro]))

        tecla = cv2.waitKey(50) & 0xFF
        if ventana_cerrada():
            break
        if tecla == 255:
            continue
        if tecla == ord("q"):
            break
        if tecla == ord("s"):
            idx = siguiente(idx, items, etiquetas)
        elif tecla == ord("b"):
            idx = max(0, idx - 1)
            etiquetas.pop(items[idx], None)
            guardar_csv(args.salida, etiquetas, args.tam)
        elif ord("1") <= tecla < ord("1") + len(clases):
            etiquetas[items[idx]] = clases[tecla - ord("1")]
            guardar_csv(args.salida, etiquetas, args.tam)
            idx = siguiente(idx, items, etiquetas)

    cv2.destroyAllWindows()
    guardar_csv(args.salida, etiquetas, args.tam)
    resumen(etiquetas, clases)
    print("Guardado:", args.salida)


if __name__ == "__main__":
    main()

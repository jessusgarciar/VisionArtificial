import argparse
import csv
import importlib.util
import os
import sys
import time

import cv2
import numpy as np

CARPETA = os.path.dirname(os.path.abspath(__file__))
LADO_PANTALLA = 1200


def cargar_entrenar():
    ruta = os.path.join(CARPETA, "05_entrenar.py")
    if not os.path.exists(ruta):
        sys.exit("Este script necesita 05_entrenar.py en la misma carpeta.")
    spec = importlib.util.spec_from_file_location("entrenar05", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def leer_puntos(ruta):
    puntos = []
    if os.path.exists(ruta):
        with open(ruta, newline="", encoding="utf-8") as f:
            for fila in csv.DictReader(f):
                puntos.append((fila["foto"], int(fila["x"]), int(fila["y"])))
    return puntos


def guardar_puntos(ruta, foto, nuevos):
    otros = [p for p in leer_puntos(ruta) if p[0] != foto]
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["foto", "x", "y"])
        w.writerows(otros)
        w.writerows([(foto, x, y) for x, y in nuevos])


def marcar(img, nombre, ruta_csv):
    alto, ancho = img.shape[:2]
    escala = min(1.0, LADO_PANTALLA / max(alto, ancho))
    base = cv2.resize(img, (int(ancho * escala), int(alto * escala)), interpolation=cv2.INTER_AREA)
    puntos = [(x, y) for f, x, y in leer_puntos(ruta_csv) if f == nombre]
    ventana = "Marcar magueyes"

    def clic(evento, x, y, flags, param):
        if evento == cv2.EVENT_LBUTTONDOWN:
            puntos.append((int(x / escala), int(y / escala)))

    cv2.namedWindow(ventana, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(ventana, clic)
    while True:
        vista = base.copy()
        for x, y in puntos:
            cv2.circle(vista, (int(x * escala), int(y * escala)), 8, (0, 255, 0), 2)
        texto = f"{nombre}   magueyes marcados: {len(puntos)}   clic: marcar   z: deshacer   q: guardar y salir"
        cv2.putText(vista, texto, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(vista, texto, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
        cv2.imshow(ventana, vista)
        tecla = cv2.waitKey(30) & 0xFF
        if tecla == ord("z") and puntos:
            puntos.pop()
        elif tecla == ord("q"):
            break
    cv2.destroyAllWindows()
    guardar_puntos(ruta_csv, nombre, puntos)
    print(f"Guardados {len(puntos)} puntos en {ruta_csv}")


def detectar(img, modelo, entrenar, tam, paso, clase):
    alto, ancho = img.shape[:2]
    posiciones = [(x, y) for y in range(0, alto - tam + 1, paso) for x in range(0, ancho - tam + 1, paso)]
    X = np.array([entrenar.caracteristicas(img[y : y + tam, x : x + tam]) for x, y in posiciones], dtype=np.float64)
    pred = modelo.predict(X)
    positivos = [p for p, c in zip(posiciones, pred) if c == clase]
    return posiciones, positivos


def construir_mascara(forma, positivos, tam):
    mascara = np.zeros(forma, dtype=np.uint8)
    for x, y in positivos:
        mascara[y : y + tam, x : x + tam] = 255
    return mascara


def evaluar(etiquetas, n_componentes, puntos, tam):
    r = max(1, tam // 4)
    alto, ancho = etiquetas.shape
    encontrados = set()
    detectados = 0
    for x, y in puntos:
        ventana = etiquetas[max(0, y - r) : min(alto, y + r + 1), max(0, x - r) : min(ancho, x + r + 1)]
        ids = set(int(v) for v in np.unique(ventana) if v > 0)
        if ids:
            detectados += 1
            encontrados |= ids
    falsas = n_componentes - len(encontrados)
    return detectados, falsas


def dibujar(img, mascara, validos, puntos, texto):
    sobre = img.copy()
    sobre[mascara > 0] = (0.5 * sobre[mascara > 0] + 0.5 * np.array((0, 0, 255))).astype(np.uint8)
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(sobre, contornos, -1, (0, 0, 255), 2)
    for x, y in puntos:
        cv2.circle(sobre, (x, y), 10, (0, 255, 0), 3)
    cv2.rectangle(sobre, (0, 0), (sobre.shape[1], 40), (30, 30, 30), -1)
    cv2.putText(sobre, texto, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (240, 240, 240), 2, cv2.LINE_AA)
    return sobre


def main():
    ap = argparse.ArgumentParser(description="Aplica el modelo a una foto completa y dibuja las detecciones")
    ap.add_argument("imagen", help="foto RGB (JPG o PNG)")
    ap.add_argument("--modelo", default="resultados_modelo/modelo.joblib", help="modelo guardado por 05_entrenar.py")
    ap.add_argument("--clase", default="", help="clase a detectar (por defecto la del modelo, o maguey)")
    ap.add_argument("--paso", type=int, default=0, help="separacion entre parches en pixeles (por defecto el tamano del parche)")
    ap.add_argument("--area-min", type=int, default=0, help="area minima (px) de una deteccion")
    ap.add_argument("--marcar", action="store_true", help="abre la foto para marcar con clic los magueyes reales")
    ap.add_argument("--referencia", default="", help="CSV de puntos marcados, para calcular aciertos y falsas alarmas")
    ap.add_argument("--puntos", default="puntos.csv", help="archivo donde se guardan los puntos marcados")
    ap.add_argument("--salida", default="resultados_deteccion", help="carpeta de resultados")
    args = ap.parse_args()

    entrenar = cargar_entrenar()
    nombre = os.path.basename(args.imagen)
    img = entrenar.leer_foto(args.imagen)

    if args.marcar:
        marcar(img, nombre, args.puntos)
        return

    if not os.path.exists(args.modelo):
        sys.exit(f"No se encontro el modelo: {args.modelo}")
    import joblib

    datos = joblib.load(args.modelo)
    modelo = datos["modelo"]
    tam = datos["tam"]
    clase = args.clase or datos.get("objetivo") or "maguey"
    if clase not in datos["clases"]:
        sys.exit(f"La clase {clase} no esta en el modelo. Clases: {', '.join(datos['clases'])}")
    if datos["caracteristicas"] != entrenar.nombres_caracteristicas():
        sys.exit("El modelo se entreno con otras caracteristicas (por ejemplo, con o sin scikit-image). Instala lo mismo que usaste al entrenar.")

    paso = args.paso or tam
    area_min = args.area_min or tam * tam
    t0 = time.time()
    posiciones, positivos = detectar(img, modelo, entrenar, tam, paso, clase)
    segundos = time.time() - t0

    mascara = construir_mascara(img.shape[:2], positivos, tam)
    n, etiquetas, stats, _ = cv2.connectedComponentsWithStats(mascara, connectivity=8)
    validos = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= area_min]
    filtrada = np.zeros_like(etiquetas)
    for nuevo, i in enumerate(validos, 1):
        filtrada[etiquetas == i] = nuevo
    mascara = (filtrada > 0).astype(np.uint8) * 255

    print(f"Foto: {nombre} ({img.shape[1]} x {img.shape[0]} px) | parche: {tam} px | paso: {paso} px")
    print(f"Parches analizados : {len(posiciones)}")
    print(f"Parches de {clase:<8}: {len(positivos)}")
    print(f"Detecciones (zonas): {len(validos)}")
    print(f"Cobertura          : {100 * np.count_nonzero(mascara) / mascara.size:.1f} %")
    print(f"Tiempo             : {segundos:.2f} s ({len(posiciones) / max(segundos, 1e-9):.0f} parches/s)")

    puntos = []
    texto = f"{clase}: {len(validos)} detecciones"
    if args.referencia:
        puntos = [(x, y) for f, x, y in leer_puntos(args.referencia) if f == nombre]
        if not puntos:
            print(f"Aviso: no hay puntos de referencia para {nombre} en {args.referencia}")
        else:
            detectados, falsas = evaluar(filtrada, len(validos), puntos, tam)
            no_detectados = len(puntos) - detectados
            recall = detectados / len(puntos)
            correctas = len(validos) - falsas
            precision = correctas / len(validos) if validos else 0.0
            print("\n---- Evaluacion con la referencia ----")
            print(f"Magueyes reales marcados : {len(puntos)}")
            print(f"Detectados               : {detectados}")
            print(f"No detectados            : {no_detectados}")
            print(f"Falsas alarmas (zonas)   : {falsas}")
            print(f"Recall                   : {recall:.2f}")
            print(f"Precision                : {precision:.2f}")
            texto += f" | detectados {detectados}/{len(puntos)} | falsas alarmas {falsas}"

    os.makedirs(args.salida, exist_ok=True)
    base = os.path.splitext(nombre)[0]
    ruta = os.path.join(args.salida, f"deteccion_{base}.png")
    ok, buf = cv2.imencode(".png", dibujar(img, mascara, validos, puntos, texto))
    if ok:
        buf.tofile(ruta)
        print("Guardado:", ruta)


if __name__ == "__main__":
    main()

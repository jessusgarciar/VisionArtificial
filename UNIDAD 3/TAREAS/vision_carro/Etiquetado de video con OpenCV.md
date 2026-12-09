# Etiquetar un video con OpenCV


## 1. Objetivo

Leer un video del dron con OpenCV, tomar un cuadro cada cierto tiempo y dibujar con el mouse una caja alrededor de cada maguey. Las etiquetas se guardan en el formato que usa YOLO, para poder entrenar un detector más adelante.

## 2. Conceptos que vas a usar

Investiga qué hace cada una de estas funciones antes de ejecutar el código.

| Función o concepto | Para qué se usa en la práctica |
|---|---|
| `cv2.VideoCapture` | Abrir el video |
| `cap.get(cv2.CAP_PROP_FPS)` | Saber cuántos cuadros por segundo tiene el video |
| `cv2.CAP_PROP_FRAME_COUNT`, `CAP_PROP_FRAME_WIDTH`, `CAP_PROP_FRAME_HEIGHT` | Total de cuadros y resolución |
| `cap.grab()` y `cap.retrieve()` | Avanzar cuadro por cuadro y decodificar solo los que se usan |
| `cv2.setMouseCallback` | Recibir los clics y movimientos del mouse |
| `cv2.EVENT_LBUTTONDOWN`, `EVENT_MOUSEMOVE`, `EVENT_LBUTTONUP` | Detectar cuándo empieza, se mueve y termina el arrastre |
| `cv2.rectangle`, `cv2.putText` | Dibujar las cajas y los textos |
| `cv2.waitKey` | Leer el teclado |
| `cv2.resize` | Reducir el cuadro para que quepa en la pantalla |
| Formato YOLO | Guardar cada caja como `clase cx cy ancho alto`, con valores entre 0 y 1 |

## 3. Material

- Un video del dron (MP4 o MOV). Si es muy pesado, redúcelo antes con la guía de FFmpeg.
- El entorno virtual activo con `opencv-python` y `numpy` instalados.
- **No** uses `opencv-python-headless`, porque esa versión no abre ventanas.

---

## 4. Código

Guárdalo como `07_etiquetar_video.py`.

```python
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
```

---

## 5. Cómo ejecutarlo

```bash
python 07_etiquetar_video.py mi_video.mp4
```

Opciones:

| Opción | Qué hace | Valor por defecto |
|---|---|---|
| `--segundos 2` | Toma un cuadro cada 2 segundos | 1 |
| `--clases "maguey,otro"` | Nombres de las clases, hasta 9 | `maguey` |
| `--salida carpeta` | Carpeta donde se guardan los resultados | `dataset_video` |

### Controles

| Acción | Qué hace |
|---|---|
| Arrastrar con el mouse | Dibuja una caja |
| `1` a `9` | Cambia la clase activa |
| `z` | Borra la última caja |
| `n` o espacio | Guarda el cuadro con sus cajas y pasa al siguiente |
| `s` | Salta el cuadro sin guardarlo |
| `q` | Sale |

Si guardas un cuadro **sin cajas**, se guarda como ejemplo de "no hay maguey". Es útil para que un detector aprenda qué no debe marcar. Si el cuadro está borroso o no estás seguro, sáltalo con `s`.

Si cierras el programa, al volver a ejecutarlo **retoma donde te quedaste**: omite los cuadros que ya tienen archivo de etiquetas.

---

## 6. Qué genera

```
dataset_video/
├── clases.txt              nombres de las clases, una por línea
├── images/
│   ├── mi_video_000000.jpg
│   └── mi_video_000030.jpg
└── labels/
    ├── mi_video_000000.txt
    └── mi_video_000030.txt
```

El número en el nombre es el número de cuadro dentro del video. Cada `.txt` tiene una línea por caja:

```
0 0.156250 0.368056 0.062500 0.097222
```

| Valor | Significado |
|---|---|
| `0` | Número de clase (la primera de `clases.txt`) |
| `0.156250` | Centro x de la caja, dividido entre el ancho de la imagen |
| `0.368056` | Centro y de la caja, dividido entre el alto de la imagen |
| `0.062500` | Ancho de la caja, dividido entre el ancho de la imagen |
| `0.097222` | Alto de la caja, dividido entre el alto de la imagen |

---

## 7. Actividades

1. Ejecuta el script con `--segundos 1` y etiqueta al menos **20 cuadros**. Dibuja la caja ajustada a cada maguey, sin dejar mucho borde.
2. Anota lo que imprime la terminal al inicio (resolución, fps, número de cuadros) y el resumen al final.
3. Abre uno de los archivos `.txt` y, con la resolución del video, calcula a mano en qué píxeles está la esquina superior izquierda de una caja.
4. **Reto de programación:** escribe un script corto que lea una imagen de `images/` y su `.txt` de `labels/`, y vuelva a dibujar las cajas sobre la imagen. Sirve para comprobar que las etiquetas quedaron bien.
   Pistas: convierte cada valor de 0–1 a píxeles multiplicando por el ancho o el alto, y recuerda que `cx` y `cy` son el **centro** de la caja, no la esquina.

---

## 8. Preguntas

1. ¿Qué resolución, cuántos cuadros por segundo y cuántos cuadros en total tiene tu video?
2. Si usas `--segundos 1` en un video de 30 fps, ¿cada cuántos cuadros se toma uno? ¿Por qué no conviene etiquetar todos los cuadros del video?
3. ¿Por qué el formato YOLO guarda las coordenadas entre 0 y 1 y no en píxeles?
4. ¿Qué problemas encontraste al dibujar las cajas? Por ejemplo, magueyes cortados en el borde, juntos entre sí o borrosos por el movimiento.
5. ¿Para qué sirve guardar cuadros sin ningún maguey?

---

## 9. Qué entregar

- Una captura de la ventana con al menos un cuadro etiquetado.
- El texto de la terminal (inicio y resumen).
- El cálculo de la actividad 3.
- El código del reto (actividad 4) y la imagen con las cajas dibujadas.
- Las respuestas a las 5 preguntas.

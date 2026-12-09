import argparse
import csv
import os
import sys

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

try:
    from skimage.feature import local_binary_pattern
except ImportError:
    local_binary_pattern = None

EXTENSIONES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
LBP_PUNTOS = 8
LBP_BINS = LBP_PUNTOS + 2


def indexar_fotos(carpeta):
    rutas = {}
    for raiz, _, archivos in os.walk(carpeta):
        for nombre in archivos:
            if os.path.splitext(nombre)[1].lower() in EXTENSIONES:
                if nombre in rutas:
                    print(f"Aviso: el nombre {nombre} esta repetido, se usa {rutas[nombre]}")
                else:
                    rutas[nombre] = os.path.join(raiz, nombre)
    return rutas


def leer_csv(ruta):
    filas = []
    with open(ruta, newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            filas.append((fila["foto"], int(fila["x"]), int(fila["y"]), int(fila["tam"]), fila["clase"]))
    return filas


def leer_foto(ruta):
    img = cv2.imdecode(np.fromfile(ruta, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"No se pudo leer la imagen: {ruta}")
    return img


def nombres_caracteristicas():
    nombres = []
    for canal in ("B", "G", "R", "H", "S", "V"):
        nombres += [f"{canal}_media", f"{canal}_desv"]
    nombres += ["ExG_media", "ExG_desv", "gris_desv", "laplaciano_var", "bordes_prop"]
    if local_binary_pattern is not None:
        nombres += [f"LBP_{i}" for i in range(LBP_BINS)]
    return nombres


def caracteristicas(parche):
    hsv = cv2.cvtColor(parche, cv2.COLOR_BGR2HSV).astype(np.float32)
    gris = cv2.cvtColor(parche, cv2.COLOR_BGR2GRAY)
    b, g, r = [parche[:, :, i].astype(np.float32) for i in range(3)]
    exg = (2 * g - r - b) / (r + g + b + 1e-6)
    valores = []
    for canal in (b, g, r, hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]):
        valores += [canal.mean(), canal.std()]
    valores += [
        exg.mean(),
        exg.std(),
        gris.std(),
        cv2.Laplacian(gris, cv2.CV_64F).var(),
        (cv2.Canny(gris, 50, 150) > 0).mean(),
    ]
    if local_binary_pattern is not None:
        lbp = local_binary_pattern(gris, LBP_PUNTOS, 1, "uniform")
        hist, _ = np.histogram(lbp, bins=LBP_BINS, range=(0, LBP_BINS))
        valores += list(hist / hist.sum())
    return valores


def construir_tabla(filas, rutas):
    por_foto = {}
    for fila in filas:
        por_foto.setdefault(fila[0], []).append(fila)
    X, y, grupos = [], [], []
    for nombre, lista in sorted(por_foto.items()):
        if nombre not in rutas:
            print(f"Aviso: no se encontro la foto {nombre}, se omiten {len(lista)} parches")
            continue
        img = leer_foto(rutas[nombre])
        alto, ancho = img.shape[:2]
        for _, x, y0, tam, clase in lista:
            if x + tam > ancho or y0 + tam > alto:
                continue
            X.append(caracteristicas(img[y0 : y0 + tam, x : x + tam]))
            y.append(clase)
            grupos.append(nombre)
        del img
    return np.array(X, dtype=np.float64), np.array(y), np.array(grupos)


def aplicar_objetivo(y, objetivo):
    if not objetivo:
        return y
    return np.where(y == objetivo, objetivo, "no_" + objetivo)


def modelos():
    return {
        "k-NN": make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=15)),
        "SVM": make_pipeline(StandardScaler(), SVC(kernel="rbf", class_weight="balanced")),
        "Random Forest": RandomForestClassifier(n_estimators=500, class_weight="balanced", random_state=0),
    }


def figura_confusion(matriz, clases, titulo, salida):
    fig, ax = plt.subplots(figsize=(1.2 * len(clases) + 3, 1.2 * len(clases) + 2.5))
    ax.imshow(matriz, cmap="Blues")
    ax.set_xticks(range(len(clases)))
    ax.set_yticks(range(len(clases)))
    ax.set_xticklabels(clases, rotation=30, ha="right")
    ax.set_yticklabels(clases)
    ax.set_xlabel("Prediccion")
    ax.set_ylabel("Etiqueta real")
    ax.set_title(titulo)
    for i in range(len(clases)):
        for j in range(len(clases)):
            ax.text(j, i, matriz[i, j], ha="center", va="center", color="black" if matriz[i, j] < matriz.max() / 2 else "white")
    plt.tight_layout()
    plt.savefig(salida, dpi=110)
    plt.close(fig)


def guardar_tabla(ruta, nombres, X, y, grupos):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["foto", "clase"] + nombres)
        for fila, clase, foto in zip(X, y, grupos):
            w.writerow([foto, clase] + [f"{v:.5f}" for v in fila])


def main():
    ap = argparse.ArgumentParser(description="Extrae caracteristicas de los parches etiquetados y entrena clasificadores")
    ap.add_argument("csv", help="archivo de etiquetas generado por 04_etiquetar.py")
    ap.add_argument("fotos", help="carpeta con las fotos usadas al etiquetar")
    ap.add_argument("--objetivo", default="", help="clase a detectar (por ejemplo maguey): agrupa todo lo demas como no_<clase>")
    ap.add_argument("--pliegues", type=int, default=5, help="numero de grupos de fotos para la validacion cruzada")
    ap.add_argument("--prueba-csv", default="", help="CSV de fotos nuevas, usado una sola vez al final como prueba")
    ap.add_argument("--salida", default="resultados_modelo", help="carpeta de resultados")
    args = ap.parse_args()

    rutas = indexar_fotos(args.fotos)
    if not rutas:
        sys.exit("No se encontraron fotos en la carpeta indicada.")
    filas = leer_csv(args.csv)
    if not filas:
        sys.exit("El CSV no tiene etiquetas.")

    nombres = nombres_caracteristicas()
    if local_binary_pattern is None:
        print("Aviso: scikit-image no esta instalado, se omite la textura LBP")

    print("Extrayendo caracteristicas...")
    X, y, grupos = construir_tabla(filas, rutas)
    if len(y) == 0:
        sys.exit("No se pudo extraer ningun parche. Revisa que los nombres de las fotos coincidan con el CSV.")
    y = aplicar_objetivo(y, args.objetivo)
    clases = sorted(set(y))
    fotos_unicas = sorted(set(grupos))

    os.makedirs(args.salida, exist_ok=True)
    guardar_tabla(os.path.join(args.salida, "caracteristicas.csv"), nombres, X, y, grupos)

    print(f"\nParches: {len(y)} | fotos: {len(fotos_unicas)} | caracteristicas: {X.shape[1]}")
    for c in clases:
        print(f"  {c:<20}{int((y == c).sum()):>6}")
    if len(clases) < 2:
        sys.exit("Se necesitan al menos dos clases para entrenar.")
    if len(fotos_unicas) < 2:
        sys.exit("Se necesitan al menos dos fotos para validar dejando fotos fuera.")

    pliegues = min(args.pliegues, len(fotos_unicas))
    cv = GroupKFold(n_splits=pliegues)
    print(f"\nValidacion cruzada por foto ({pliegues} grupos de fotos)")
    print(f"{'Modelo':<16}{'Exactitud':>11}{'F1 macro':>10}")
    resultados = {}
    for nombre, modelo in modelos().items():
        pred = cross_val_predict(modelo, X, y, groups=grupos, cv=cv)
        resultados[nombre] = (accuracy_score(y, pred), f1_score(y, pred, average="macro"), pred)
        print(f"{nombre:<16}{resultados[nombre][0]:>11.3f}{resultados[nombre][1]:>10.3f}")

    mejor = max(resultados, key=lambda k: resultados[k][1])
    pred = resultados[mejor][2]
    print(f"\nMejor modelo segun F1 macro: {mejor}\n")
    print(classification_report(y, pred, labels=clases, zero_division=0))
    matriz = confusion_matrix(y, pred, labels=clases)
    salida_fig = os.path.join(args.salida, "matriz_confusion.png")
    figura_confusion(matriz, clases, f"{mejor}: validacion dejando fotos fuera", salida_fig)
    print("Guardado:", salida_fig)

    final = modelos()[mejor].fit(X, y)

    if args.prueba_csv:
        filas_p = leer_csv(args.prueba_csv)
        Xp, yp, _ = construir_tabla(filas_p, rutas)
        if len(yp):
            yp = aplicar_objetivo(yp, args.objetivo)
            pred_p = final.predict(Xp)
            print("\n---- Prueba final con fotos nuevas ----")
            print(f"Parches de prueba: {len(yp)} | exactitud: {accuracy_score(yp, pred_p):.3f}")
            print(classification_report(yp, pred_p, labels=clases, zero_division=0))
            figura_confusion(
                confusion_matrix(yp, pred_p, labels=clases),
                clases,
                f"{mejor}: prueba final",
                os.path.join(args.salida, "matriz_confusion_prueba.png"),
            )
        else:
            print("Aviso: no se pudo extraer ningun parche del CSV de prueba")

    try:
        import joblib

        ruta_modelo = os.path.join(args.salida, "modelo.joblib")
        tam = filas[0][3]
        joblib.dump({"modelo": final, "clases": clases, "caracteristicas": nombres, "tam": tam, "objetivo": args.objetivo}, ruta_modelo)
        print("Guardado:", ruta_modelo)
    except ImportError:
        print("Aviso: joblib no esta instalado, no se guardo el modelo")


if __name__ == "__main__":
    main()

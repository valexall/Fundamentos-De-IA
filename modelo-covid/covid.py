import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import tensorflow as tf
import keras

from pathlib import Path
from PIL import Image, ImageOps
from sklearn.model_selection import train_test_split


ruta = Path("../data/covid19")


datos = []

for conjunto in ["train", "test"]:

    for carpeta in (ruta / conjunto).iterdir():

        if not carpeta.is_dir():
            continue

        for archivo in carpeta.iterdir():

            if archivo.suffix.lower() in [".jpg", ".jpeg", ".png"]:

                with Image.open(archivo) as img:

                    datos.append({
                        "ruta": str(archivo),
                        "clase": carpeta.name,
                        "conjunto": conjunto,
                        "ancho": img.width,
                        "alto": img.height,
                        "modo": img.mode
                    })

df = pd.DataFrame(datos)

df.head()


# Información general

df.info()

print("Total de imágenes:", len(df))
print("Clases:", df["clase"].unique())
print("Valores faltantes:", df.isnull().sum())


# Distribución de clases y conjuntos

distribucion = pd.crosstab(
    df["clase"],
    df["conjunto"]
)

distribucion


# Distribución de clases

distribucion.plot(
    kind="bar",
    figsize=(8, 4),
    rot=0
)

plt.title("Distribución de clases")
plt.xlabel("Clase")
plt.ylabel("Cantidad de imágenes")
plt.legend(title="Conjunto")
plt.tight_layout()
plt.show()



# Analizando las dimensiones de las imágenes

df[["ancho", "alto"]].describe()


# Distribución de dimensiones de las imágenes

plt.figure(figsize=(7, 5))

plt.scatter(
    df["ancho"],
    df["alto"],
    alpha=0.5
)

plt.title("Dimensiones de las imágenes")
plt.xlabel("Ancho (píxeles)")
plt.ylabel("Alto (píxeles)")
plt.grid(alpha=0.3)
plt.show()


# canales de las  imágenes

df["modo"].value_counts()


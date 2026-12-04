# %% [markdown]
# # Importar las librerías

# %%
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import keras

from pathlib import Path
from PIL import Image, ImageOps
from sklearn.model_selection import train_test_split

# %% [markdown]
# # Análisis exploratorio de datos

# %%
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

# %%
# Información general

df.info()

print("Total de imágenes:", len(df))
print("Clases:", df["clase"].unique())
print("Valores faltantes:", df.isnull().sum())

# %%
# Distribución de clases y conjuntos

distribucion = pd.crosstab(
    df["clase"],
    df["conjunto"]
)

distribucion

# %%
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

# %%
# Analizando las dimensiones de las imágenes

df[["ancho", "alto"]].describe()

# %%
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

# %%
# canales de las  imágenes

df["modo"].value_counts()

# %%
# vizualizar una muestra de imágenes de cada clase

clases = sorted(df["clase"].unique())

plt.figure(figsize=(12, 4))

for i, clase in enumerate(clases):

    muestra = df[
        (df["clase"] == clase) &
        (df["conjunto"] == "train")
    ].sample(1, random_state=42)

    imagen = Image.open(muestra.iloc[0]["ruta"])

    plt.subplot(1, len(clases), i + 1)
    plt.imshow(imagen, cmap="gray")
    plt.title(clase)
    plt.axis("off")

plt.tight_layout()
plt.show()

# %%
# Detectar duplicados

import hashlib

df["hash"] = df["ruta"].apply(
    lambda ruta: hashlib.sha256(
        Path(ruta).read_bytes()
    ).hexdigest()
)

duplicados = df[df.duplicated("hash", keep=False)]

print("Imágenes involucradas en duplicados:", len(duplicados))

duplicados[["ruta", "clase", "conjunto"]]

# %% [markdown]
# # Preprocesamiento

# %%
# Codificación de etiquetas

clases = sorted(df["clase"].unique())

etiquetas = {
    clase: i
    for i, clase in enumerate(clases)
}

df["etiqueta"] = df["clase"].map(etiquetas)

print(etiquetas)

# %%
# Separación de los conjuntos de datos

df_train = df[df["conjunto"] == "train"]
df_test = df[df["conjunto"] == "test"]

df_train, df_val = train_test_split(
    df_train,
    test_size=0.2,
    random_state=42,
    stratify=df_train["etiqueta"]
)

# %%
# Transformación de imágenes

IMG_SIZE = 128

def preprocesar(datos):

    imagenes = []

    for ruta in datos["ruta"]:

        with Image.open(ruta) as img:

            # MobileNetV2 fue preentrenada con imágenes RGB.
            # Las radiografías se convierten a tres canales compatibles.
            img = img.convert("RGB")

            # Redimensionar conservando las proporciones
            img = ImageOps.pad(
                img,
                (IMG_SIZE, IMG_SIZE)
            )

            imagenes.append(np.array(img))

    X = np.array(imagenes, dtype="float32")

    # Se conserva el rango [0, 255]. El preprocesamiento específico de
    # MobileNetV2 se incluye dentro del modelo.

    y = datos["etiqueta"].to_numpy(dtype="int32")

    return X, y

# %%
# Aplicar el preprocesamiento

X_train, y_train = preprocesar(df_train)
X_val, y_val = preprocesar(df_val)
X_test, y_test = preprocesar(df_test)

# %%
# Verificar los datos procesados

print("ENTRENAMIENTO")
print(X_train.shape)
print(y_train.shape)

print("\nVALIDACIÓN")
print(X_val.shape)
print(y_val.shape)

print("\nPRUEBA")
print(X_test.shape)
print(y_test.shape)

print("\nRANGO DE PÍXELES")
print("Mínimo:", X_train.min())
print("Máximo:", X_train.max())

# %%
# Comparar antes y después del preprocesamiento

original = Image.open(df_train.iloc[0]["ruta"])

plt.figure(figsize=(8, 4))

plt.subplot(1, 2, 1)
plt.imshow(original, cmap="gray")
plt.title("Imagen original")
plt.axis("off")

plt.subplot(1, 2, 2)
plt.imshow(X_train[0].astype("uint8"))
plt.title("Imagen preprocesada")
plt.axis("off")

plt.tight_layout()
plt.show()

# %% [markdown]
# # Modelo preentrenado

# %%
keras.utils.set_random_seed(42)

# Base convolucional preentrenada en ImageNet. Se congela para conservar
# las características visuales aprendidas y entrenar únicamente el
# clasificador nuevo con las radiografías.
base_model = keras.applications.MobileNetV2(
    input_shape=(IMG_SIZE, IMG_SIZE, 3),
    include_top=False,
    weights="imagenet"
)
base_model.trainable = False

data_augmentation = keras.Sequential(
    [
        keras.layers.RandomRotation(0.03),
        keras.layers.RandomZoom(0.05),
        keras.layers.RandomTranslation(0.03, 0.03),
    ],
    name="aumento_datos"
)

entradas = keras.Input(
    shape=(IMG_SIZE, IMG_SIZE, 3),
    name="radiografia"
)

x = data_augmentation(entradas)
x = keras.applications.mobilenet_v2.preprocess_input(x)
x = base_model(x, training=False)
x = keras.layers.GlobalAveragePooling2D()(x)
x = keras.layers.Dropout(0.3)(x)

salidas = keras.layers.Dense(
    len(clases),
    activation="softmax",
    name="clasificacion"
)(x)

modelo = keras.Model(entradas, salidas, name="covid_mobilenetv2")

# %% [markdown]
# # Compilar el modelo

# %%
modelo.compile(
    optimizer=keras.optimizers.Adam(
        learning_rate=0.001
    ),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

# %% [markdown]
# # Configuración de los callbacks

# %%
early_stopping = keras.callbacks.EarlyStopping(
    monitor="val_loss",
    patience=10,
    restore_best_weights=True,
    verbose=1
)

reduce_lr = keras.callbacks.ReduceLROnPlateau(
    monitor="val_loss",
    factor=0.5,
    patience=3,
    min_lr=1e-6,
    verbose=1
)

# %% [markdown]
# # Entrenamiento del modelo

# %%
# Verificar la arquitectura
modelo.summary()

# %%
historial = modelo.fit(
    X_train,
    y_train,
    validation_data=(X_val, y_val),
    epochs=150,
    batch_size=32,
    callbacks=[reduce_lr, early_stopping]
)

# %% [markdown]
# # Evaluación del modelo

# %%
# Evaluar entrenamiento, validación y prueba
train_loss, train_acc = modelo.evaluate(X_train, y_train, verbose=0)
val_loss, val_acc = modelo.evaluate(X_val, y_val, verbose=0)
test_loss, test_acc = modelo.evaluate(X_test, y_test, verbose=0)

resultados = pd.DataFrame({
    "Conjunto": ["Entrenamiento", "Validación", "Prueba"],
    "Loss": [train_loss, val_loss, test_loss],
    "Accuracy (%)": [
        train_acc * 100,
        val_acc * 100,
        test_acc * 100
    ]
})

resultados.round(4)

# %%
# Realizar las predicciones

y_prob = modelo.predict(X_test, verbose=0)

y_pred = np.argmax(y_prob, axis=1)

# %%
# Reporte de clasificación

from sklearn.metrics import classification_report

print(classification_report(
    y_test,
    y_pred,
    labels=np.arange(len(clases)),
    target_names=clases,
    zero_division=0
))

# %%
# Matriz de confusión

from sklearn.metrics import ConfusionMatrixDisplay

ConfusionMatrixDisplay.from_predictions(
    y_test,
    y_pred,
    labels=np.arange(len(clases)),
    display_labels=clases,
    cmap="Blues",
    values_format="d"
)

plt.title("Matriz de confusión")
plt.tight_layout()
plt.show()

# %%
# Curva de Accuracy

plt.figure(figsize=(8, 4))

plt.plot(
    historial.history["accuracy"],
    label="Entrenamiento"
)

plt.plot(
    historial.history["val_accuracy"],
    label="Validación"
)

plt.title("Accuracy del modelo")
plt.xlabel("Épocas")
plt.ylabel("Accuracy")
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()
plt.show()

# %%
# Curva de Loss

plt.figure(figsize=(8, 4))

plt.plot(
    historial.history["loss"],
    label="Entrenamiento"
)

plt.plot(
    historial.history["val_loss"],
    label="Validación"
)

plt.title("Pérdida del modelo")
plt.xlabel("Épocas")
plt.ylabel("Loss")
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()
plt.show()

# %%
# Evolución del Learning Rate

plt.figure(figsize=(8, 4))

plt.plot(
    historial.history["learning_rate"],
    marker="o",
    markersize=3
)

plt.title("Evolución del Learning Rate")
plt.xlabel("Épocas")
plt.ylabel("Learning Rate")
plt.yscale("log")
plt.grid(alpha=0.3)
plt.tight_layout()
plt.show()

# %%
# Curvas ROC y AUC

from sklearn.metrics import roc_curve, auc, roc_auc_score
from sklearn.preprocessing import label_binarize

y_test_bin = label_binarize(
    y_test,
    classes=np.arange(len(clases))
)

plt.figure(figsize=(8, 6))

for i, clase in enumerate(clases):

    fpr, tpr, _ = roc_curve(
        y_test_bin[:, i],
        y_prob[:, i]
    )

    roc_auc = auc(fpr, tpr)

    plt.plot(
        fpr,
        tpr,
        label=f"{clase} (AUC = {roc_auc:.4f})"
    )

plt.plot([0, 1], [0, 1], "k--")

plt.title("Curvas ROC multiclase")
plt.xlabel("Tasa de falsos positivos")
plt.ylabel("Tasa de verdaderos positivos")
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()
plt.show()

auc_macro = roc_auc_score(
    y_test,
    y_prob,
    multi_class="ovr",
    average="macro"
)

print(f"AUC Macro: {auc_macro:.4f}")

# %%
# Visualización de predicciones

indices = np.random.choice(
    len(X_test),
    size=9,
    replace=False
)

plt.figure(figsize=(12, 10))

for i, indice in enumerate(indices):

    real = clases[y_test[indice]]
    predicha = clases[y_pred[indice]]

    color = "green" if real == predicha else "red"

    plt.subplot(3, 3, i + 1)

    plt.imshow(
        X_test[indice].squeeze(),
        cmap="gray"
    )

    plt.title(
        f"Real: {real}\nPredicción: {predicha}",
        color=color
    )

    plt.axis("off")

plt.tight_layout()
plt.show()

# %%
# Resumen de las métricas finales

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score
)

metricas = pd.DataFrame({
    "Métrica": [
        "Accuracy",
        "Precision Macro",
        "Recall Macro",
        "F1-score Macro",
        "AUC Macro"
    ],
    "Resultado": [
        accuracy_score(y_test, y_pred),
        precision_score(
            y_test, y_pred, average="macro", zero_division=0
        ),
        recall_score(
            y_test, y_pred, average="macro", zero_division=0
        ),
        f1_score(
            y_test, y_pred, average="macro", zero_division=0
        ),
        auc_macro
    ]
})

metricas.round(4)

# %%
train_loss, train_acc = modelo.evaluate(
    X_train, y_train, verbose=0
)

val_loss, val_acc = modelo.evaluate(
    X_val, y_val, verbose=0
)

print("ENTRENAMIENTO")
print(f"Loss: {train_loss:.4f}")
print(f"Accuracy: {train_acc * 100:.2f}%")

print("\nVALIDACIÓN")
print(f"Loss: {val_loss:.4f}")
print(f"Accuracy: {val_acc * 100:.2f}%")

print("\nDIFERENCIA")
print(f"Accuracy: {(train_acc - val_acc) * 100:.2f} pp")



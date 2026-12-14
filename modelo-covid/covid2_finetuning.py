"""Clasificación de radiografías de COVID-19 usando fine-tuning.

El modelo parte de MobileNetV2 preentrenada con ImageNet. Primero se entrena
la nueva cabeza de clasificación y después se descongelan las últimas capas
convolucionales para ajustar sus pesos al conjunto de radiografías.
"""

from pathlib import Path

import keras
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image, ImageOps
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split


keras.utils.set_random_seed(42)

IMG_SIZE = 128
DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "covid19"


def construir_dataframe():
    datos = []

    for conjunto in ["train", "test"]:
        for carpeta in (DATA_DIR / conjunto).iterdir():
            if not carpeta.is_dir():
                continue

            for archivo in carpeta.iterdir():
                if archivo.suffix.lower() in [".jpg", ".jpeg", ".png"]:
                    datos.append(
                        {
                            "ruta": str(archivo),
                            "clase": carpeta.name,
                            "conjunto": conjunto,
                        }
                    )

    return pd.DataFrame(datos)


def preprocesar(datos):
    imagenes = []

    for ruta in datos["ruta"]:
        with Image.open(ruta) as img:
            # MobileNetV2 espera imágenes RGB de tres canales.
            img = img.convert("RGB")
            img = ImageOps.pad(img, (IMG_SIZE, IMG_SIZE))
            imagenes.append(np.array(img))

    # Se conserva [0, 255]; preprocess_input se aplica dentro del modelo.
    X = np.asarray(imagenes, dtype="float32")
    y = datos["etiqueta"].to_numpy(dtype="int32")
    return X, y


def construir_modelo(num_clases):
    base_model = keras.applications.MobileNetV2(
        input_shape=(IMG_SIZE, IMG_SIZE, 3),
        include_top=False,
        weights="imagenet",
    )

    entradas = keras.Input(
        shape=(IMG_SIZE, IMG_SIZE, 3),
        name="radiografia",
    )
    x = keras.applications.mobilenet_v2.preprocess_input(entradas)
    # training=False mantiene BatchNormalization en modo inferencia durante
    # el fine-tuning, lo cual es más estable con conjuntos pequeños.
    x = base_model(x, training=False)
    x = keras.layers.GlobalAveragePooling2D()(x)
    x = keras.layers.Dropout(0.3)(x)
    salidas = keras.layers.Dense(
        num_clases,
        activation="softmax",
        name="clasificacion",
    )(x)

    modelo = keras.Model(entradas, salidas, name="covid_mobilenetv2_finetuning")
    return modelo, base_model


def compilar(modelo, learning_rate):
    modelo.compile(
        optimizer=keras.optimizers.Adam(learning_rate=learning_rate),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )


def main():
    df = construir_dataframe()
    clases = sorted(df["clase"].unique())
    etiquetas = {clase: i for i, clase in enumerate(clases)}
    df["etiqueta"] = df["clase"].map(etiquetas)

    df_train = df[df["conjunto"] == "train"]
    df_test = df[df["conjunto"] == "test"]
    df_train, df_val = train_test_split(
        df_train,
        test_size=0.2,
        random_state=42,
        stratify=df_train["etiqueta"],
    )

    X_train, y_train = preprocesar(df_train)
    X_val, y_val = preprocesar(df_val)
    X_test, y_test = preprocesar(df_test)

    modelo, base_model = construir_modelo(len(clases))

    early_stopping = keras.callbacks.EarlyStopping(
        monitor="val_loss",
        patience=8,
        restore_best_weights=True,
        verbose=1,
    )
    reduce_lr = keras.callbacks.ReduceLROnPlateau(
        monitor="val_loss",
        factor=0.5,
        patience=3,
        min_lr=1e-7,
        verbose=1,
    )

    # Fase 1: se inicializa la nueva cabeza de clasificación.
    # Esta fase permite que la cabeza aprenda antes de modificar la base.
    base_model.trainable = False
    compilar(modelo, learning_rate=1e-3)
    print("\nFASE 1: entrenamiento de la cabeza")
    historial_cabeza = modelo.fit(
        X_train,
        y_train,
        validation_data=(X_val, y_val),
        epochs=20,
        batch_size=32,
        callbacks=[reduce_lr, early_stopping],
    )

    # Fase 2: FINE-TUNING.
    # Se descongelan únicamente las últimas 30 capas de MobileNetV2.
    base_model.trainable = True
    fine_tune_from = max(0, len(base_model.layers) - 30)

    for layer in base_model.layers[:fine_tune_from]:
        layer.trainable = False

    for layer in base_model.layers[fine_tune_from:]:
        # Se mantienen congeladas las BatchNormalization por estabilidad.
        layer.trainable = not isinstance(layer, keras.layers.BatchNormalization)

    # Es obligatorio recompilar después de cambiar trainable.
    compilar(modelo, learning_rate=1e-5)
    print("\nFASE 2: fine-tuning de las últimas capas")
    modelo.summary()
    historial_finetuning = modelo.fit(
        X_train,
        y_train,
        validation_data=(X_val, y_val),
        epochs=80,
        batch_size=32,
        callbacks=[reduce_lr, early_stopping],
        initial_epoch=len(historial_cabeza.epoch),
    )

    train_loss, train_acc = modelo.evaluate(X_train, y_train, verbose=0)
    val_loss, val_acc = modelo.evaluate(X_val, y_val, verbose=0)
    test_loss, test_acc = modelo.evaluate(X_test, y_test, verbose=0)

    y_prob = modelo.predict(X_test, verbose=0)
    y_pred = np.argmax(y_prob, axis=1)

    print("\nREPORTE DE CLASIFICACIÓN")
    print(
        classification_report(
            y_test,
            y_pred,
            labels=np.arange(len(clases)),
            target_names=clases,
            zero_division=0,
        )
    )

    resultados = pd.DataFrame(
        {
            "Conjunto": ["Entrenamiento", "Validación", "Prueba"],
            "Loss": [train_loss, val_loss, test_loss],
            "Accuracy (%)": [train_acc * 100, val_acc * 100, test_acc * 100],
        }
    )
    print("\nRESULTADOS")
    print(resultados.round(4).to_string(index=False))

    metricas = {
        "Accuracy": accuracy_score(y_test, y_pred),
        "Precision Macro": precision_score(
            y_test, y_pred, average="macro", zero_division=0
        ),
        "Recall Macro": recall_score(
            y_test, y_pred, average="macro", zero_division=0
        ),
        "F1-score Macro": f1_score(
            y_test, y_pred, average="macro", zero_division=0
        ),
    }
    print("\nMÉTRICAS DE PRUEBA")
    for nombre, valor in metricas.items():
        print(f"{nombre}: {valor:.4f}")

    ConfusionMatrixDisplay.from_predictions(
        y_test,
        y_pred,
        labels=np.arange(len(clases)),
        display_labels=clases,
        cmap="Blues",
        values_format="d",
    )
    plt.title("Matriz de confusión - Fine-tuning")
    plt.tight_layout()
    plt.show()

    # Se combinan las historias de ambas fases para visualizar el entrenamiento.
    accuracy = historial_cabeza.history["accuracy"] + historial_finetuning.history[
        "accuracy"
    ]
    val_accuracy = historial_cabeza.history["val_accuracy"] + historial_finetuning.history[
        "val_accuracy"
    ]

    plt.figure(figsize=(8, 4))
    plt.plot(accuracy, label="Entrenamiento")
    plt.plot(val_accuracy, label="Validación")
    plt.axvline(
        len(historial_cabeza.epoch) - 1,
        color="gray",
        linestyle="--",
        label="Inicio del fine-tuning",
    )
    plt.title("Accuracy - Fine-tuning")
    plt.xlabel("Épocas")
    plt.ylabel("Accuracy")
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    main()

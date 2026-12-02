
from pathlib import Path
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import tensorflow as tf

from sklearn.metrics import classification_report, confusion_matrix, ConfusionMatrixDisplay, precision_recall_fscore_support, roc_auc_score, roc_curve
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

tf.keras.utils.set_random_seed(42)
print("TensorFlow:", tf.__version__)

# Ruta del archivo CSV del conjunto de datos.
ruta_datos = r"C:\Users\richa\Desktop\UNAMBA\SEMESTRES\SEMESTRE VIII\FUNDAMENTOS DE IA\CODIGO\data\dengue\datos_abiertos_vigilancia_dengue_2000_2025_0.csv"
datos = pd.read_csv(ruta_datos, low_memory=False)
print("Tamaño original:", datos.shape)
datos.head()

# Conservar solamente los diagnósticos C (confirmado) y P (probable).
datos["tipo_dx"] = datos["tipo_dx"].astype(str).str.strip().str.upper()
datos = datos[datos["tipo_dx"].isin(["C", "P"])].copy()

print("Cantidad por clase:")
print(datos["tipo_dx"].value_counts())

# Seleccionar las variables que usará la red neuronal.
columnas = [
    "ano", "semana", "edad", "enfermedad", "diagnostic",
    "tipo_edad", "sexo", "departamento", "provincia",
]

caracteristicas = datos[columnas].copy()
etiquetas = datos["tipo_dx"].map({"C": 0, "P": 1}).to_numpy()

# Convertir las variables categóricas a columnas numéricas.
caracteristicas = pd.get_dummies(caracteristicas, dummy_na=True)
caracteristicas = caracteristicas.fillna(caracteristicas.median()).astype("float32")

# Separar los datos para entrenar y evaluar el modelo.
datos_entrenamiento, datos_prueba, etiquetas_entrenamiento, etiquetas_prueba = train_test_split(
    caracteristicas, etiquetas, test_size=0.20, random_state=42, stratify=etiquetas
)

# Escalar los datos para facilitar el aprendizaje.
escalador = StandardScaler()
datos_entrenamiento = escalador.fit_transform(datos_entrenamiento).astype("float32")
datos_prueba = escalador.transform(datos_prueba).astype("float32")

print("Datos de entrenamiento:", datos_entrenamiento.shape)
print("Datos de prueba:", datos_prueba.shape)

# Definir la arquitectura del perceptrón multicapa.
class MLP(tf.keras.Model):
    def __init__(self):
        super().__init__()
        self.dense1 = tf.keras.layers.Dense(128, activation="relu")
        self.dropout1 = tf.keras.layers.Dropout(0.25)
        self.dense2 = tf.keras.layers.Dense(64, activation="relu")
        self.dropout2 = tf.keras.layers.Dropout(0.20)
        self.salida = tf.keras.layers.Dense(1, activation="sigmoid")

    def call(self, inputs, training=False):
        x = self.dense1(inputs)
        x = self.dropout1(x, training=training)
        x = self.dense2(x)
        x = self.dropout2(x, training=training)
        return self.salida(x)

# Crear el modelo y mostrar su arquitectura.
modelo = MLP()
modelo(tf.zeros((1, datos_entrenamiento.shape[1])))
modelo.summary()

# Configurar el modelo y la función de pérdida.
modelo.compile(
    optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
    loss="binary_crossentropy",
    metrics=["accuracy"],
)

# Reducir la tasa de aprendizaje cuando la validación se estanca.
reducir_tasa = tf.keras.callbacks.ReduceLROnPlateau(
    monitor="val_loss",
    factor=0.5,
    patience=2,
    min_lr=0.00001,
    verbose=1,
)

# Detener el entrenamiento y recuperar los mejores pesos.
detener_entrenamiento = tf.keras.callbacks.EarlyStopping(
    monitor="val_loss",
    patience=5,
    restore_best_weights=True,
    verbose=1,
)

# Entrenar usando una parte de los datos para validación.
historial = modelo.fit(
    datos_entrenamiento,
    etiquetas_entrenamiento,
    validation_split=0.20,
    epochs=40,
    batch_size=1024,
    callbacks=[reducir_tasa, detener_entrenamiento],
    verbose=2,
)

metricas = historial.history
epocas = range(1, len(metricas["loss"]) + 1)

plt.figure(figsize=(12, 4))
plt.subplot(1, 2, 1)
plt.plot(epocas, metricas["accuracy"], label="Entrenamiento")
plt.plot(epocas, metricas["val_accuracy"], label="Validación")
plt.title("Accuracy")
plt.xlabel("Época")
plt.legend()

plt.subplot(1, 2, 2)
plt.plot(epocas, metricas["loss"], label="Entrenamiento")
plt.plot(epocas, metricas["val_loss"], label="Validación")
plt.title("Pérdida")
plt.xlabel("Época")
plt.legend()
plt.tight_layout()
plt.show()

# Obtener las probabilidades y convertirlas en clases.
probabilidades = modelo.predict(datos_prueba, verbose=0).ravel()
predicciones = (probabilidades >= 0.5).astype(int)

perdida, exactitud = modelo.evaluate(datos_prueba, etiquetas_prueba, verbose=0)
print(f"Pérdida de prueba: {perdida:.4f}")
print(f"Exactitud de prueba: {exactitud:.4f}")

# Calcular precision, recall y F1 para cada clase.
precision, recall, f1, soporte = precision_recall_fscore_support(
    etiquetas_prueba,
    predicciones,
    labels=[0, 1],
    zero_division=0,
)

print(classification_report(
    etiquetas_prueba, predicciones, target_names=["C", "P"], zero_division=0
))
print("F1 por clase:")
print(f"Clase C: {f1[0]:.4f}")
print(f"Clase P: {f1[1]:.4f}")

# Mostrar la matriz de confusión.
matriz = confusion_matrix(etiquetas_prueba, predicciones)
ConfusionMatrixDisplay(
    matriz, display_labels=["C", "P"]
).plot(cmap="Blues", values_format="d")
plt.title("Matriz de confusión")
plt.show()

# Calcular y graficar el área bajo la curva ROC.
auc = roc_auc_score(etiquetas_prueba, probabilidades)
falsos_positivos, verdaderos_positivos, _ = roc_curve(
    etiquetas_prueba, probabilidades
)
plt.plot(falsos_positivos, verdaderos_positivos, label=f"AUC = {auc:.4f}")
plt.plot([0, 1], [0, 1], "--", color="gray")
plt.xlabel("Tasa de falsos positivos")
plt.ylabel("Tasa de verdaderos positivos")
plt.title("Curva ROC")
plt.legend()
plt.show()
print("ROC-AUC:", round(auc, 4))

# Definir la carpeta donde se guardarán el modelo y las métricas.
salida = Path(r"C:\Users\richa\Desktop\UNAMBA\SEMESTRES\SEMESTRE VIII\FUNDAMENTOS DE IA\CODIGO\2do-examen-practico")
salida.mkdir(exist_ok=True)

# Guardar el modelo entrenado.
modelo.save(salida / "mlp_tipo_dx.keras")

# Guardar las métricas principales en formato JSON.
resultados = {
    "exactitud": float(exactitud),
    "perdida": float(perdida),
    "roc_auc": float(auc),
    "f1_por_clase": {
        "C": float(f1[0]),
        "P": float(f1[1]),
    },
    "matriz_confusion": matriz.tolist(),
}
(salida / "mlp_metrics.json").write_text(
    json.dumps(resultados, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("Modelo guardado en:", salida)

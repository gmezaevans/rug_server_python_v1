#!/bin/bash

# Verificar que se haya proporcionado un archivo como argumento
if [[ -z "$1" ]]; then
    echo "Uso: $0 archivo.txt"
    exit 1
fi

# Nombre del archivo de entrada
ARCHIVO_ENTRADA="$1"

# Verifica si el archivo existe
if [[ ! -f "$ARCHIVO_ENTRADA" ]]; then
    echo "El archivo '$ARCHIVO_ENTRADA' no existe."
    exit 1
fi

# Nombre del archivo de salida (prefijado con 'unicos_')
ARCHIVO_SALIDA="unicos_$ARCHIVO_ENTRADA"


# Verifica si el archivo existe
if [[ ! -f "$ARCHIVO_ENTRADA" ]]; then
    echo "El archivo $ARCHIVO_ENTRADA no existe."
    exit 1
fi

# Ordena y elimina duplicados
sort "$ARCHIVO_ENTRADA" | uniq > "$ARCHIVO_SALIDA"

echo "Valores únicos guardados en $ARCHIVO_SALIDA"


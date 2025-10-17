#!/bin/bash

# Verifica que se haya pasado un archivo como argumento
if [ -z "$1" ]; then
    echo "Uso: $0 <archivo_con_marcas>"
    exit 1
fi

archivo="$1"

# Verifica que el archivo exista
if [ ! -f "$archivo" ]; then
    echo "Error: el archivo '$archivo' no existe."
    exit 1
fi

# Iterar cada línea (marca)
while IFS= read -r marca || [ -n "$marca" ]; do
    # Saltar líneas vacías
    if [ -n "$marca" ]; then
        echo "Buscando marca: $marca"
        curl -s -X POST "http://200.0.0.95:8000/search" \
            -H "Content-Type: application/json" \
            -d "{\"mode\":\"desc_bienes\",\"value\":\"$marca\",\"upsert\":\"false\"}"
        echo -e "\n------------------------------------\n"
     # Espera aleatoria entre 5 y 10 minutos
        sleep_time=$((300 + RANDOM % 301))
        echo "Esperando $((sleep_time / 60)) minutos y $((sleep_time % 60)) segundos antes de continuar..."
        sleep "$sleep_time"
        echo "Reanudando..."
    fi
done < "$archivo"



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

# Archivo de marcas procesadas
log_file="marcas_procesadas.txt"
# Crear si no existe
[ -f "$log_file" ] || : > "$log_file"

# Iterar cada línea (marca)
while IFS= read -r marca || [ -n "$marca" ]; do
    # Saltar líneas vacías
    if [ -n "$marca" ]; then
        # Eliminar espacios en blanco al inicio y final
        marca=$(echo "$marca" | xargs)
        marca=${marca%$'\r'}
        json=$(printf '{"mode":"desc_bienes","value":"%s","upsert":true}' "$marca")
        echo "JSON: $json"
        echo "Buscando marca: $marca"
        curl -s -X POST "http://200.0.0.95:8000/search" \
            -H "Content-Type: application/json" \
            --data-raw "$json"
        echo -e "\n------------------------------------\n"
        # Registrar marca procesada con timestamp
        echo "$(date +'%Y-%m-%d %H:%M:%S') | $marca" >> "$log_file"
        # Espera aleatoria robusta (~2.5–5 minutos)
        gen_rand() {
            if command -v od >/dev/null 2>&1; then
                #echo $(( $(od -An -N2 -tu2 /dev/urandom | tr -d ' ') % 151 ))
                echo $(( $(od -An -N2 -tu2 /dev/urandom | tr -d ' ') % 5 ))
            else
                # Fallback si no existe /dev/urandom
                #echo $(( $(date +%s) % 151 ))
                echo $(( $(date +%s) % 5 ))
            fi
        }
        sleep_time=$((5 + $(gen_rand)))
        # Fallback si por alguna razón quedó vacío o no numérico
        #case "$sleep_time" in ''|*[!0-9]*) sleep_time=180 ;; esac
        case "$sleep_time" in ''|*[!0-9]*) sleep_time=3 ;; esac
        echo "Esperando $((sleep_time / 60)) minutos y $((sleep_time % 60)) segundos antes de continuar..."
        sleep_time=1
        sleep "$sleep_time"
        echo "Reanudando..."
    fi
done < "$archivo"



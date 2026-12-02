#!/bin/bash
# ==============================================================================
# Script: capture_traffic.sh
# Local de execução: VM monitor (interface espelhada do roteador)
# Função: Captura pacotes espelhados pelo roteador com tcpdump
# Suporte a durações: 1h, 2h, 5h ou valor em segundos
# ==============================================================================

parse_duration() {
    local input=$1
    case "$input" in
        1h|1H) echo 3600 ;;
        2h|2H) echo 7200 ;;
        5h|5H) echo 18000 ;;
        *)
            if [[ "$input" =~ ^[0-9]+$ ]]; then
                echo "$input"
            else
                echo 7200 # padrão 2 horas
            fi
            ;;
    esac
}

RAW_DURATION="${1:-2h}"
DURATION=$(parse_duration "$RAW_DURATION")
INTERFACE="${2:-eth2}"
TIPO_TRAFEGO="${3:-geral}" # opcional: legitimo, bruteforce, geral
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
OUTPUT_FILE="/vagrant/datasets/trafego_${TIPO_TRAFEGO}_${RAW_DURATION}_${TIMESTAMP}.pcap"

mkdir -p "$(dirname "$OUTPUT_FILE")"

echo "=============================================================================="
echo " [CAPTURADOR DE TRÁFEGO - MONITOR]"
echo " Interface de escuta : ${INTERFACE}"
echo " Duração configurada : ${RAW_DURATION} (${DURATION} segundos)"
echo " Tipo de tráfego     : ${TIPO_TRAFEGO}"
echo " Arquivo de saída    : ${OUTPUT_FILE}"
echo "=============================================================================="
echo "Pressione Ctrl + C para encerrar antecipadamente."
echo ""

if ! command -v tcpdump &> /dev/null; then
    echo "❌ Erro: tcpdump não encontrado! Instale com: sudo apt-get install -y tcpdump"
    exit 1
fi

# Captura com tcpdump usando timeout
sudo timeout --preserve-status "${DURATION}" tcpdump -i "${INTERFACE}" -w "${OUTPUT_FILE}" -U 2>&1 | tee /tmp/tcpdump_output.log

echo ""
echo "Captura finalizada."

if [ -f "$OUTPUT_FILE" ]; then
    SIZE=$(du -h "$OUTPUT_FILE" | cut -f1)
    PACKET_COUNT=$(tcpdump -r "$OUTPUT_FILE" 2>/dev/null | wc -l)
    echo "✅ PCAP salvo: ${OUTPUT_FILE}"
    echo "   Tamanho    : ${SIZE}"
    echo "   Pacotes    : ${PACKET_COUNT}"
else
    echo "❌ Erro: arquivo PCAP não foi gerado!"
    exit 1
fi


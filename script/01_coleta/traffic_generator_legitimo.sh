#!/bin/bash
# ==============================================================================
# Script: traffic_generator_legitimo.sh
# Local de execução: VM cliente_externo (192.168.56.11)
# Função: Simula tráfego normal (HTTP, ICMP, conexões de sessão SSH)
# Suporte a durações: 1h, 2h, 5h ou segundos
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
TARGET_SERVER="192.168.57.20"
LOG_FILE="/tmp/traffic_legitimo_${RAW_DURATION}_$(date +%s).log"
END_TIME=$(($(date +%s) + DURATION))

echo "=============================================================================="
echo " [GERADOR DE TRÁFEGO LEGÍTIMO - CLIENTE EXTERNO]"
echo " Servidor Alvo       : ${TARGET_SERVER}"
echo " Duração configurada : ${RAW_DURATION} (${DURATION} segundos)"
echo " Log de execução     : ${LOG_FILE}"
echo "=============================================================================="
echo "Pressione Ctrl + C para interromper."
echo ""

trap "echo -e '\nTráfego legítimo interrompido pelo usuário.'; exit 0" SIGINT SIGTERM

ciclo=1
while [ $(date +%s) -lt $END_TIME ]; do
    AGORA=$(date '+%H:%M:%S')
    echo "[$AGORA] Ciclo $ciclo: Gerando requisições legítimas..." | tee -a "$LOG_FILE"

    # 1. Requisições HTTP (Nginx no servidor) com paginação e variações
    for i in {1..8}; do
        curl -s --connect-timeout 2 "http://${TARGET_SERVER}/" > /dev/null 2>&1 &
    done

    # 2. Conectividade ICMP (ping de teste de latência)
    ping -c 3 "${TARGET_SERVER}" > /dev/null 2>&1 &

    # 3. Sessão SSH legítima (conecta, executa comando simples e encerra de forma limpa)
    # Usa StrictHostKeyChecking=no e BatchMode para autenticação não interativa
    timeout 5 ssh -o StrictHostKeyChecking=no -o ConnectTimeout=3 -o BatchMode=yes vagrant@${TARGET_SERVER} "uptime" > /dev/null 2>&1 &

    # Intervalo com leve aleatoriedade para simular comportamento humano
    sleep $((1 + RANDOM % 3))
    ((ciclo++))
done

echo ""
echo "✅ Geração de tráfego legítimo concluída com sucesso (${RAW_DURATION})."


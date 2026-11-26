#!/bin/bash
# ==============================================================================
# PIPELINE COMPLETO DO TCC - SISTEMA DE DETECÇÃO DE INTRUSÃO (ML)
# Orquestra: Coleta (1h, 2h, 5h) -> Extração -> Rotulagem -> Treinamento -> Avaliação
# ==============================================================================

set -e

VAGRANT_DIR="/vagrant"
SCRIPT_DIR="${VAGRANT_DIR}/script"
DATASETS_DIR="${VAGRANT_DIR}/datasets"
MONITOR_INTERFACE="${MONITOR_INTERFACE:-eth2}"

# Cores para terminal
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[INFO]${NC} $1" >&2; }
log_warn() { echo -e "${YELLOW}[AVISO]${NC} $1" >&2; }
log_err()  { echo -e "${RED}[ERRO]${NC} $1" >&2; }

# Validar se está no monitor para ações de captura e IDS
if [[ ! -f /etc/hostname ]] || ! grep -q "monitor" /etc/hostname 2>/dev/null; then
    log_warn "Aviso: Para capturar tráfego ou rodar o IDS, execute este script dentro da VM monitor."
    log_info "Comando para conectar: vagrant ssh monitor"
fi

mkdir -p "$DATASETS_DIR"

mostrar_menu() {
    echo ""
    echo -e "${BLUE}======================================================================${NC}"
    echo -e "${GREEN}      PIPELINE DO TCC - SISTEMA DE DETECÇÃO DE INTRUSÃO (ML)         ${NC}"
    echo -e "${BLUE}======================================================================${NC}"
    echo " 1. Coleta de Tráfego LEGÍTIMO   (Opções: 1h, 2h ou 5h)"
    echo " 2. Coleta de BRUTE FORCE SSH     (Opções: 1h, 2h ou 5h)"
    echo " 3. Extrair Features dos PCAPs    (Streaming Scapy PcapReader + 14 Features)"
    echo " 4. Consolidar Datasets Rotulados (Merge Benigno + Malicioso)"
    echo " 5. Treinar Modelo Decision Tree  (Métricas: Acurácia, F1, Matriz de Confusão)"
    echo " 6. Avaliar Comparativo           (Tabela Comparativa 1h vs 2h vs 5h)"
    echo " 7. Iniciar IDS em Tempo Real     (Monitoramento contínuo + Alertas Zabbix)"
    echo " 8. Teste Rápido de Validação     (60 segundos de captura e teste)"
    echo " 9. Listar Datasets e Arquivos"
    echo " 0. Sair"
    echo -e "${BLUE}======================================================================${NC}"
    echo ""
}

executar_coleta() {
    local tipo=$1
    local dur=$2
    log_info "Iniciando captura de tráfego $tipo por $dur..."
    log_warn "ATENÇÃO: Em outro terminal (na VM cliente_externo), inicie o gerador correspondente:"
    if [[ "$tipo" == "legitimo" ]]; then
        echo "  vagrant ssh cliente_externo"
        echo "  cd /vagrant && bash script/01_coleta/traffic_generator_legitimo.sh $dur"
    else
        echo "  vagrant ssh cliente_externo"
        echo "  cd /vagrant && bash script/01_coleta/traffic_generator_malicioso.sh $dur"
    fi
    echo ""
    read -p "Pressione ENTER assim que o gerador estiver rodando..."

    bash "$SCRIPT_DIR/01_coleta/capture_traffic.sh" "$dur" "$MONITOR_INTERFACE" "$tipo"
}

extrair_todas_features() {
    log_info "Extraindo features de todos os arquivos PCAP em $DATASETS_DIR..."
    local pcap_count=0
    for pcap in "$DATASETS_DIR"/*.pcap; do
        if [[ -f "$pcap" ]]; then
            ((pcap_count++))
            local base=$(basename "$pcap" .pcap)
            local label=""
            if [[ "$pcap" =~ legitimo ]]; then
                label="0"
            elif [[ "$pcap" =~ bruteforce ]]; then
                label="1"
            fi

            local csv_out="$DATASETS_DIR/${base}_features.csv"
            if [[ ! -f "$csv_out" ]]; then
                log_info "Processando: $base"
                python3 "$SCRIPT_DIR/02_processamento/extract_features.py" \
                    --pcap "$pcap" \
                    --output "$csv_out" \
                    --label "$label"
            else
                log_warn "CSV já existente para $base (ignorando extração repetida)."
            fi
        fi
    done

    if [[ $pcap_count -eq 0 ]]; then
        log_warn "Nenhum arquivo .pcap encontrado em $DATASETS_DIR."
    else
        log_info "Extração de features concluída com sucesso."
    fi
}

consolidar_dataset() {
    log_info "Consolidando datasets rotulados..."
    python3 "$SCRIPT_DIR/02_processamento/merge_labeled_datasets.py" \
        --legitimo "$DATASETS_DIR"/*legitimo*_features*.csv \
        --malicioso "$DATASETS_DIR"/*bruteforce*_features*.csv \
        --saida "$DATASETS_DIR/dataset_final_tcc.csv"
}

treinar_modelo() {
    local ds="${DATASETS_DIR}/dataset_final_tcc.csv"
    if [[ ! -f "$ds" ]]; then
        log_err "Dataset consolidado não encontrado ($ds). Execute a opção 4 primeiro!"
        return 1
    fi
    python3 "$SCRIPT_DIR/03_treinamento/train_model.py" --dataset "$ds"
}

comparar_simulacoes() {
    python3 "$SCRIPT_DIR/03_treinamento/evaluate_models.py" \
        --ds1h "$DATASETS_DIR/dataset_1h.csv" \
        --ds2h "$DATASETS_DIR/dataset_2h.csv" \
        --ds5h "$DATASETS_DIR/dataset_5h.csv"
}

iniciar_ids() {
    log_info "Iniciando módulo IDS em tempo real..."
    sudo python3 "$SCRIPT_DIR/04_monitoramento/ids_detector.py" --interface "$MONITOR_INTERFACE"
}

teste_rapido() {
    log_info "=== TESTE RÁPIDO DO PIPELINE (60 segundos) ==="
    log_warn "Inicie o gerador legítimo na VM cliente_externo:"
    echo "  bash script/01_coleta/traffic_generator_legitimo.sh 60"
    read -p "Pressione ENTER para capturar..."
    bash "$SCRIPT_DIR/01_coleta/capture_traffic.sh" "60" "$MONITOR_INTERFACE" "teste"

    local pcap_teste=$(ls -t "$DATASETS_DIR"/trafego_teste_*.pcap 2>/dev/null | head -1)
    if [[ -n "$pcap_teste" ]]; then
        local csv_teste="${pcap_teste%.pcap}_features.csv"
        python3 "$SCRIPT_DIR/02_processamento/extract_features.py" --pcap "$pcap_teste" --output "$csv_teste" --label "0"
        log_info "Teste concluído com sucesso! Registros gerados:"
        tail -n +2 "$csv_teste" | wc -l
    fi
}

listar_dados() {
    echo ""
    log_info "=== ARQUIVOS EM $DATASETS_DIR ==="
    echo -e "${YELLOW}PCAPs:${NC}"
    ls -lh "$DATASETS_DIR"/*.pcap 2>/dev/null || echo "Nenhum arquivo .pcap"
    echo -e "\n${YELLOW}CSVs de Features:${NC}"
    ls -lh "$DATASETS_DIR"/*_features*.csv 2>/dev/null || echo "Nenhum arquivo CSV"
    echo -e "\n${YELLOW}Dataset Consolidado:${NC}"
    ls -lh "$DATASETS_DIR"/dataset_final_tcc.csv 2>/dev/null || echo "Dataset consolidado ainda não criado"
    echo ""
}

# Se chamado via argumento
if [[ $# -gt 0 ]]; then
    case "$1" in
        legitimo)  executar_coleta "legitimo" "${2:-1h}" ;;
        malicioso) executar_coleta "bruteforce" "${2:-1h}" ;;
        extrair)   extrair_todas_features ;;
        merge)     consolidar_dataset ;;
        treinar)   treinar_modelo ;;
        ids)       iniciar_ids ;;
        teste)     teste_rapido ;;
        status)    listar_dados ;;
        *)         log_err "Opção desconhecida: $1. Use: legitimo|malicioso|extrair|merge|treinar|ids|teste|status" ;;
    esac
    exit 0
fi

# Loop interativo
while true; do
    mostrar_menu
    read -p "Selecione uma opção [0-9]: " opt
    case "$opt" in
        1)
            echo "Selecione a duração: 1) 1 hora  2) 2 horas  3) 5 horas"
            read -p "Opção: " d_opt
            case "$d_opt" in
                1) executar_coleta "legitimo" "1h" ;;
                2) executar_coleta "legitimo" "2h" ;;
                3) executar_coleta "legitimo" "5h" ;;
                *) log_err "Opção inválida" ;;
            esac
            ;;
        2)
            echo "Selecione a duração: 1) 1 hora  2) 2 horas  3) 5 horas"
            read -p "Opção: " d_opt
            case "$d_opt" in
                1) executar_coleta "bruteforce" "1h" ;;
                2) executar_coleta "bruteforce" "2h" ;;
                3) executar_coleta "bruteforce" "5h" ;;
                *) log_err "Opção inválida" ;;
            esac
            ;;
        3) extrair_todas_features ;;
        4) consolidar_dataset ;;
        5) treinar_modelo ;;
        6) comparar_simulacoes ;;
        7) iniciar_ids ;;
        8) teste_rapido ;;
        9) listar_dados ;;
        0) log_info "Encerrando."; exit 0 ;;
        *) log_err "Opção inválida." ;;
    esac
done

# Guia de Execução: Pipeline de Dados e Machine Learning do TCC

Este documento apresenta o passo a passo completo para executar os scripts do projeto, desde a geração do tráfego na rede virtualizada até o treinamento comparativo de modelos de Machine Learning, escolha do melhor algoritmo e monitoramento em tempo real com Zabbix.

---

## 📁 Estrutura de Pastas e Scripts

```
script/
├── 01_coleta/
│   ├── capture_traffic.sh            # Captura pacotes espelhados no monitor (1h, 2h, 5h)
│   ├── traffic_generator_legitimo.sh # Simula tráfego normal (HTTP, ICMP, sessões SSH)
│   └── traffic_generator_malicioso.sh# Simula ataque contínuo de Brute Force SSH via Hydra
│
├── 02_processamento/
│   ├── extract_features.py           # Extrator de features por fluxo via streaming (14 features)
│   └── merge_labeled_datasets.py     # Consolida os CSVs em um dataset final rotulado
│
├── 03_treinamento/
│   ├── train_model.py                # Treina Decision Tree (versão original simplificada)
│   ├── evaluate_models.py            # Compara desempenho nas janelas de 1h, 2h e 5h
│   └── treinar_comparativo_modelos.py# Treina MÚLTIPLOS modelos e gera gráficos comparativos (NOVO)
│
├── 04_monitoramento/
│   └── ids_detector.py               # Sensor IDS em tempo real com alertas no Zabbix
│
├── pipeline_completo.sh              # Menu interativo que automatiza todo o fluxo
├── capture_traffic.sh
├── extract_features.py
├── merge_labeled_datasets.py
├── traffic_generator_legitimo.sh
├── traffic_generator_malicioso.sh
└── README.md                         # Este arquivo
```

---

## 🚀 Passo a Passo de Execução

Todos os comandos abaixo devem ser executados **dentro da VM `monitor`**, exceto o passo 1 que é feito no host Windows.

### Pré-requisito: Ambiente Virtualizado

As 4 VMs devem estar provisionadas e rodando:
- `cliente_externo` (192.168.56.11)
- `roteador` (192.168.56.254 / 57.254 / 58.254)
- `servidor` (192.168.57.20)
- `monitor` (192.168.57.12 / 58.12)

No host Windows (PowerShell ou CMD):
```bash
cd D:\faculdade\TCC
vagrant up
```

---

### Passo 1: Conectar na VM monitor

```bash
vagrant ssh monitor
cd /vagrant
```

A pasta do projeto está sincronizada automaticamente em `/vagrant` dentro da VM.

---

### Passo 2: Verificar o dataset disponível

Você já possui capturas feitas. Verifique quais datasets existem:

```bash
ls -lh datasets/2_horas/
```

Arquivo esperado para treinamento:
```
datasets/2_horas/dataset_final_tcc.csv
```

Se esse arquivo não existir, você precisa primeiro gerar as coletas (Passo 2 alternativo abaixo) ou usar um dataset já pronto.

---

### Passo 2 (alternativo): Gerar e capturar tráfego (se ainda não tiver datasets)

Este passo é necessário apenas se você não tiver os PCAPs/CSVs prontos.

#### 2a. Captura de tráfego legítimo (2 terminal simultâneos)

**Terminal 1 (monitor - captura):**
```bash
bash script/01_coleta/capture_traffic.sh 2h eth2 legitimo
```

**Terminal 2 (cliente_externo - gera tráfego):**
```bash
vagrant ssh cliente_externo
cd /vagrant
bash script/01_coleta/traffic_generator_legitimo.sh 2h
```

#### 2b. Captura de tráfego malicioso (Brute Force SSH)

**Terminal 1 (monitor - captura):**
```bash
bash script/01_coleta/capture_traffic.sh 2h eth2 bruteforce
```

**Terminal 2 (cliente_externo - gera ataque):**
```bash
vagrant ssh cliente_externo
cd /vagrant
bash script/01_coleta/traffic_generator_malicioso.sh 2h
```

> ⏱️ Você pode repetir para `1h` ou `5h` conforme desejar comparar janelas temporais.

---

### Passo 3: Extrair features dos PCAPs (PCAP → CSV)

Dentro da VM `monitor`, converta os arquivos PCAP capturados em CSVs de features:

```bash
# Exemplo para o tráfego legítimo mais recente
PCAP_LEGITIMO=$(find datasets -maxdepth 1 -type f -name 'trafego_legitimo_*.pcap' | sort | tail -n 1)
python3 script/02_processamento/extract_features.py \
    --pcap "$PCAP_LEGITIMO" \
    --output datasets/legitimo_features.csv \
    --label 0

# Exemplo para o tráfego malicioso mais recente
PCAP_BRUTEFORCE=$(find datasets -maxdepth 1 -type f -name 'trafego_bruteforce_*.pcap' | sort | tail -n 1)
python3 script/02_processamento/extract_features.py \
    --pcap "$PCAP_BRUTEFORCE" \
    --output datasets/bruteforce_features.csv \
    --label 1
```

O extrator usa `PcapReader` (streaming) com idle timeout de 30 segundos, processando grandes capturas com baixo consumo de RAM.

---

### Passo 4: Consolidar dataset final (Merge)

Une os CSVs legítimo e malicioso em um único dataset rotulado:

```bash
python3 script/02_processamento/merge_labeled_datasets.py \
    --legitimo datasets/*legitimo*_features*.csv \
    --malicioso datasets/*bruteforce*_features*.csv \
    --saida datasets/2_horas/dataset_final_tcc.csv
```

O script exibirá a contagem de amostras e a distribuição percentual entre as classes (ex: 57,76% ataque, 42,24% benigno).

---

### Passo 5: Treinamento comparativo de modelos de ML (FOCO ATUAL)

Este é o passo onde você treina **vários modelos**, compara métricas, gera gráficos e escolhe o melhor para o IDS.

#### 5a. Instalar dependências de visualização (primeira vez apenas)

```bash
pip3 install matplotlib seaborn
```

Opcional, se quiser incluir XGBoost na comparação:
```bash
pip3 install xgboost
```

#### 5b. Executar o treinamento comparativo

Use o dataset de 2 horas que você já possui:

```bash
python3 script/03_treinamento/treinar_comparativo_modelos.py \
    --dataset datasets/2_horas/dataset_final_tcc.csv \
    --graficos datasets/resultados_comparativo
```

> ℹ️  Este script **não escolhe automaticamente o melhor modelo** e **não salva nenhum arquivo .joblib**.  
> Ele apenas treina todos os modelos, exibe as métricas no terminal, salva o relatório em CSV e gera os gráficos para você analisar e escolher manualmente.

#### 5c. O que o script faz automaticamente

| Ação | Descrição |
|------|-----------|
| Treina 6 modelos | Decision Tree, Random Forest, Regressão Logística, SVM, Naive Bayes, KNN (+ XGBoost se instalado) |
| Divide dados | 80% treino, 20% teste (estratificado) |
| Calcula métricas | Acurácia, Precisão, Recall, F1-Score, FPR, tempo de treino e inferência |
| Gera relatório CSV | `datasets/resultados_comparativo/relatorio_comparativo.csv` |
| Gera gráfico comparativo | `comparativo_todos_modelos.png` — todos os modelos lado a lado |
| Gera gráfico individual | `metricas_<modelo>.png` — um gráfico separado para cada modelo |

#### 5d. Interpretando a saída no terminal

Ao final, você verá uma tabela semelhante a esta:

```
================================================================================
 [TABELA COMPARATIVA FINAL]
================================================================================
                 Modelo  Acurácia  Precisão    Recall  F1-Score  FPR (%)  Inferência (ms/fluxo)
0     Random Forest    0.9823     0.9750     0.9900     0.9824   1.25          0.0450
1  Decision Tree       0.9645     0.9500     0.9800     0.9648   2.10          0.0120
2   Regressão Logística 0.9412     0.9200     0.9600     0.9398   3.45          0.0310
...
```

**Como escolher o melhor modelo:**
- **F1-Score**: priorize o mais alto (equilíbrio entre precisão e recall).
- **Recall da classe 1 (ataque)**: quanto maior, menos ataques passam batido.
- **FPR (%)**: quanto menor, menos falsos alarmes no Zabbix.
- **Inferência (ms/fluxo)**: para tempo real na borda, quanto menor melhor.

Após analisar a tabela e os gráficos, você escolhe manualmente qual modelo usar.

---

### Passo 6: Usar o modelo escolhido no IDS em tempo real

Após analisar a tabela e os gráficos, escolha qual modelo deseja usar.
Salve esse modelo com o nome esperado pelo `ids_detector.py` (exemplo: se escolheu Random Forest, treine apenas ele ou renomeie o arquivo):

```bash
# Exemplo: usando o modelo Decision Tree já existente no projeto
sudo python3 script/04_monitoramento/ids_detector.py \
    --interface eth2 \
    --model script/03_treinamento/ids_decision_tree.joblib
```

Ou, se quiser salvar um modelo específico com um nome fixo, treine esse modelo individualmente (usando o `train_model.py` original) e então aponte o IDS para ele.

Quando houver ataque de Brute Force SSH na rede:
1. O sensor detecta o fluxo anômalo em tempo real.
2. Registra alerta no terminal e em `/var/log/tcc_ids_alerts.log`.
3. Dispara notificação via `zabbix_sender` para o Zabbix Server.
4. Aplica throttling (máximo 1 alerta a cada 5s por IP atacante).

Para testar, rode o gerador malicioso na `cliente_externo` enquanto o IDS está ativo.

---

### Passo 7: Comparativo acadêmico 1h vs 2h vs 5h

Se você gerou datasets para as três janelas temporais, gere a tabela comparativa para a monografia:

```bash
python3 script/03_treinamento/evaluate_models.py \
    --ds1h datasets/dataset_1h.csv \
    --ds2h datasets/dataset_2h.csv \
    --ds5h datasets/dataset_5h.csv
```

Essa tabela pode ser copiada diretamente para o capítulo de Resultados.

---

## ⚡ Atalho: Menu Interativo (`pipeline_completo.sh)

```bash
vagrant ssh monitor
cd /vagrant
bash script/pipeline_completo.sh
```

O menu oferece:
1. Coleta de tráfego legítimo
2. Coleta de brute force SSH
3. Extração de features dos PCAPs
4. Consolidação de datasets rotulados
5. Treinamento do modelo Decision Tree (original)
6. Avaliação comparativa (1h vs 2h vs 5h)
7. Iniciar IDS em tempo real
8. Teste rápido de validação (60s)
9. Listar datasets e arquivos
0. Sair

---

## 📊 Gráficos Gerados (para a monografia)

Após o Passo 5, verifique a pasta `datasets/resultados_comparativo/`:

| Arquivo | Uso na monografia |
|---------|-------------------|
| `barras_comparativo_metricas.png` | Comparativo visual de acurácia, precisão, recall, F1 entre modelos |
| `matriz_confusao_todos.png` | Matrizes de confusão de todos os modelos em uma grade |
| `matriz_confusao_<modelo>.png` | Matriz detalhada de cada modelo individualmente |
| `curvas_roc.png` | Curvas ROC com AUC para modelos probabilísticos |
| `importancia_features_<modelo>.png` | Top 10 features mais relevantes (para árvores) |
| `relatorio_comparativo.csv` | Tabela pronta para copiar para Excel/LibreOffice e monografia |

---

## 🧠 Critérios de Viabilidade do TCC

| Critério | Valor alvo |
|----------|------------|
| Acurácia mínima | 85% |
| Precisão média mínima | 90% |
| Recall mínimo por classe | 80% |
| Falsos positivos | < 5% |
| Tempo de inferência | < 50ms por fluxo |
| Memória do modelo | < 100 MB |
| CPU overhead no roteador | < 15% |

---

## 📝 Justificativa Acadêmica (Banca)

Se a banca perguntar por que não usou técnicas de balanceamento (SMOTE, undersampling, `class_weight`):

> *"O dataset apresentou distribuição de 57,76% ataque e 42,24% benigno, caracterizando desbalanceamento leve (menor que 60/40). Optou-se por treinar os modelos sem técnicas de balanceamento, visando manter a simplicidade do método, a reprodutibilidade dos resultados e evitar a introdução de dados sintéticos que não representam tráfego real da rede. As métricas foram avaliadas por classe (precisão, recall e F1 de cada uma), não apenas a acurácia global."*

---

## 🔧 Solução de Problemas Comuns

| Problema | Solução |
|----------|---------|
| `No module named 'matplotlib'` | Rode `pip3 install matplotlib seaborn` |
| `Arquivo CSV não encontrado` | Verifique se está em `/vagrant/datasets/2_horas/dataset_final_tcc.csv` |
| `Modelo não carrega na VM` | Certifique-se de que `scikit-learn`, `joblib`, `pandas` e `numpy` estão instalados na VM (já vêm no playbook Ansible) |
| `IDS não detecta ataque` | Verifique se a interface `eth2` está em modo promíscuo e se o tcpdump está capturando na `monitor` |
| `Zabbix não recebe alerta` | Confirme que `zabbix-server` e `apache2` estão rodando na VM monitor |

---

## 📄 Arquivos Principais do Projeto

- `proposta_TCC.txt` — Especificação técnica completa (topologia, endereçamento, regras tc, features, modelos, métricas)
- `andamento_atualizado.txt` — Status do projeto e checklist de execução
- `Vagrantfile` — Definição das 4 VMs
- `ansible/playbook.yml` — Provisionamento automático das VMs
- `regulamento/regras-TCC-CSRTC-2018.pdf` — Regulamento do curso
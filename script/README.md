# Guia de Execução - TCC: Sistema de Detecção de Intrusão (IDS)

Este documento é um **roteiro passo a passo** para executar o projeto do TCC, desde a coleta de dados até a escolha do melhor modelo de Machine Learning para o IDS.

---

## 📋 Visão Geral do Projeto

O objetivo é detectar ataques de **Brute Force SSH** usando Machine Learning. O fluxo é:

```
1. Coleta de tráfego (PCAP)  →  2. Extração de features (CSV)
                                    ↓
3. Treinamento + medição de recursos  →  4. Escolha do melhor modelo
                                    ↓
5. Implantação no IDS em tempo real com Zabbix
```

---

## 🖥️ Ambiente

As 4 máquinas virtuais (Vagrant + VirtualBox):
- `cliente_externo` (192.168.56.11) — gera tráfego legítimo e ataque
- `roteador` (192.168.56.254 / 57.254 / 58.254) — espelha o tráfego
- `servidor` (192.168.57.20) — alvo (Nginx + SSH)
- `monitor` (192.168.57.12 / 58.12) — roda o IDS e o Zabbix

Todos os comandos abaixo são executados **dentro da VM `monitor`**:
```bash
vagrant ssh monitor
cd /vagrant
```

---

## Passo 1: Verificar se o dataset existe

Você já possui o dataset de 2 horas pronto. Confirme:

```bash
ls -lh datasets/2_horas/dataset_final_tcc.csv
```

Se não existir, você precisa primeiro gerar as coletas de tráfego (Passo 0, veja o final deste arquivo).

---

## Passo 2: Gerar CSV com métricas de cada modelo como IDS (FOCO ATUAL)

Este passo gera um **arquivo CSV** com todas as métricas de cada modelo. Ele é dividido em **dois scripts**:

1. **Script 1**: Treina os modelos, simula cada um como IDS e salva o CSV
2. **Script 2**: Lê o CSV e gera todos os gráficos

Essa separação deixa mais simples de explicar na banca: primeiro você gera os dados, depois gera as visualizações.

### 2a. Instalar dependências (primeira vez apenas)

```bash
pip3 install matplotlib seaborn psutil
```

Opcional, se quiser incluir XGBoost na comparação:
```bash
pip3 install xgboost
```

### 2b. Executar o Script 1 — Gerar CSV de métricas

Use o dataset de 2 horas que você já possui:

```bash
python3 script/03_treinamento/gerar_metricas_modelos.py \
    --dataset datasets/2_horas/dataset_final_tcc.csv \
    --saida documentos/resultados_comparativo/relatorio_modelos_ids.csv \
    --duracao-ids 8
```

> ℹ️  Este script treina cada modelo, simula ele rodando como IDS por 8 segundos (inferências contínuas em loop), mede CPU e memória reais do sistema durante essa operação, e salva tudo em CSV.
>
> Se algum valor de CPU aparecer como 0.0%, aumente o tempo com `--duracao-ids 15` ou `20`.

### 2c. Executar o Script 2 — Gerar gráficos a partir do CSV

```bash
python3 script/03_treinamento/gerar_graficos_metricas.py \
    --csv documentos/resultados_comparativo/relatorio_modelos_ids.csv \
    --saida documentos/resultados_comparativo
```

### 2d. O que você vai ver na tela (Script 1)

O script exibe uma tabela com os resultados de cada modelo:

| Modelo | Acurácia | Precisão | Recall | F1-Score | CPU IDS (%) | Memória IDS (MB) | Inferência (ms/fluxo) |
|--------|----------|----------|--------|----------|-------------|------------------|----------------------|
| Decision Tree | XX% | XX% | XX% | XX% | XX% | XX MB | X.XXXX ms |
| Random Forest | XX% | XX% | XX% | XX% | XX MB | X.XXXX ms |
| ... | ... | ... | ... | ... | ... | ... | ... |

O CSV fica salvo em `documentos/resultados_comparativo/relatorio_modelos_ids.csv`.

### 2e. Onde ficam os arquivos gerados (após o Script 2)

Tudo fica salvo em `documentos/resultados_comparativo/`:

| Arquivo | O que contém |
|---------|-------------|
| `comparativo_todos_modelos.png` | Gráfico final comparando todos os modelos lado a lado |
| `matriz_confusao_todos.png` | Matriz de confusão (TP/TN/FP/FN) de cada modelo |
| `metricas_decision_tree.png` | Gráfico individual do Decision Tree com todas as métricas |
| `metricas_random_forest.png` | Mesmo para Random Forest |
| `metricas_*.png` | Um gráfico individual para cada modelo |
| `relatorio_modelos_ids.csv` | Tabela completa com todos os números |

---

## Passo 3: Escolher o melhor modelo (para explicar na banca)

Use esta tabela de critérios:

| Critério | O que procurar | Por que importa |
|----------|---------------|-----------------|
| **F1-Score** | Quanto mais alto, melhor | Equilíbrio entre detectar ataques e não gerar alarmes falsos |
| **Recall** | Quanto mais alto, melhor | Menos ataques passam batido |
| **CPU IDS (%)** | Quanto menor, melhor (limite: 15%) | O IDS não pode sobrecarregar o roteador |
| **Memória IDS (MB)** | Quanto menor, melhor (limite: 100 MB) | A VM monitor tem apenas 1 GB de RAM |
| **Inferência (ms/fluxo)** | Quanto menor, melhor (limite: 50ms) | Precisa classificar fluxos em tempo real |

**Exemplo de argumento para a banca:**

> *"Escolhemos o Decision Tree porque apresentou F1-Score de XX% com consumo de apenas X% de CPU e XX MB de memória, atendendo a todos os critérios de viabilidade do TCC."*

---

## Passo 4: Usar o modelo escolhido no IDS em tempo real

Após escolher o modelo, salve-o com o nome esperado pelo script do IDS:

```bash
# Exemplo se escolheu Decision Tree
sudo python3 script/04_monitoramento/ids_detector.py \
    --interface eth2 \
    --model script/03_treinamento/ids_decision_tree.joblib
```

O IDS vai:
1. Capturar tráfego espelhado na interface eth2
2. Classificar cada fluxo SSH com o modelo escolhido
3. Se detectar Brute Force, enviar alerta para o Zabbix
4. Aplicar throttling (máximo 1 alerta a cada 5s por IP atacante)

---

## Passo 0 (se ainda não tiver o dataset)

Se você ainda não gerou as capturas de tráfego:

```bash
# Terminal 1 (monitor - captura)
bash script/01_coleta/capture_traffic.sh 2h eth2 bruteforce

# Terminal 2 (cliente_externo - gera ataque)
vagrant ssh cliente_externo
cd /vagrant
bash script/01_coleta/traffic_generator_malicioso.sh 2h
```

Depois extraia as features e faça o merge:

```bash
python3 script/02_processamento/extract_features.py \
    --pcap datasets/trafego_bruteforce_*.pcap \
    --output datasets/bruteforce_features.csv \
    --label 1

python3 script/02_processamento/merge_labeled_datasets.py \
    --legitimo datasets/*legitimo*_features*.csv \
    --malicioso datasets/*bruteforce*_features*.csv \
    --saida datasets/2_horas/dataset_final_tcc.csv
```

---

## 📊 Gráficos para a Monografia

Após o Passo 2, use estas imagens na monografia e slides:

| Arquivo | Uso sugerido |
|---------|-------------|
| `comparativo_todos_modelos.png` | Capítulo de Resultados — comparativo visual de todos os modelos |
| `matriz_confusao_todos.png` | Capítulo de Resultados — matriz de confusão de cada modelo |
| `metricas_<modelo>.png` | Capítulo de Resultados — métricas individuais de cada modelo |
| `relatorio_modelos_ids.csv` | Anexo — tabela completa com todos os números |

---

## 🎯 Critérios de Viabilidade do TCC

| Critério | Valor alvo |
|----------|------------|
| Acurácia mínima | 85% |
| Precisão média mínima | 90% |
| Recall mínimo por classe | 80% |
| Falsos positivos | < 5% |
| Tempo de inferência | < 50ms por fluxo |
| Memória do modelo | < 100 MB |
| CPU overhead (como IDS) | < 15% |

---

## 📄 Arquivos do Projeto

- `proposta_TCC.txt` — Especificação técnica completa
- `andamento_atualizado.txt` — Status e checklist
- `Vagrantfile` — Definição das 4 VMs
- `ansible/playbook.yml` — Provisionamento das VMs
- `script/03_treinamento/gerar_metricas_modelos.py` — Script 1: gera CSV com métricas
- `script/03_treinamento/gerar_graficos_metricas.py` — Script 2: gera gráficos a partir do CSV
- `script/04_monitoramento/ids_detector.py` — IDS em tempo real
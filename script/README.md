# Guia de execução - IDS para detecção de brute force SSH

Este guia descreve a execução do laboratório e dos scripts disponíveis no
repositório. O projeto está na etapa de avaliação: **Regressão Logística e
Decision Tree são candidatas e devem ser treinadas e avaliadas separadamente**.
Ainda não foi escolhida a versão final. Os dois modelos não formam um ensemble
nem devem ser executados juntos como um único detector.

## Arquitetura

O ambiente usa Vagrant, VirtualBox, Ubuntu 22.04 e quatro VMs:

| VM | Endereços principais | Função |
|---|---|---|
| `cliente_externo` | `192.168.56.11` | Gera tráfego legítimo e tentativas SSH de laboratório |
| `roteador` | `192.168.56.254`, `192.168.57.254`, `192.168.58.254` | Roteamento e espelhamento de tráfego |
| `servidor` | `192.168.57.20` | Alvo de teste: Nginx e SSH |
| `monitor` | `192.168.57.12`, `192.168.58.12` | Captura espelhada, scripts de ML e Zabbix |

O roteador encaminha tráfego entre as redes externa (`192.168.56.0/24`) e
interna (`192.168.57.0/24`). O tráfego espelhado é enviado pela interface de
monitoramento (`192.168.58.0/24`). Os nomes `eth1`/`eth2`/`eth3` são os usados
atualmente pelo Vagrantfile e pelo playbook; confirme-os na VM se a imagem ou
ordem dos adaptadores mudar.

## Preparar o ambiente

Na raiz do repositório, verificar e iniciar as VMs:

```bash
vagrant status
vagrant up
vagrant provision
```

Para entrar no monitor:

```bash
vagrant ssh monitor
cd /vagrant
```

O playbook instala dependências de sistema e as bibliotecas Python usadas pelo
IDS. `psutil`, `matplotlib`, `seaborn` e `xgboost` não são todos provisionados
pelo playbook; são necessários apenas para os scripts ou medições que os
utilizam. A inclusão do XGBoost na comparação depende de ele estar instalado e
compatível com as versões de pandas e Python disponíveis.

## Fluxo de dados

1. Capturar PCAP na VM `monitor` usando `script/01_coleta/capture_traffic.sh`.
2. Gerar tráfego controlado na VM `cliente_externo`.
3. Extrair features com `script/02_processamento/extract_features.py`.
4. Mesclar CSVs rotulados com `script/02_processamento/merge_labeled_datasets.py`.
5. Treinar e avaliar os candidatos separadamente.
6. Após a escolha e validação, integrar o modelo escolhido ao IDS e validar a
   entrega de alertas no Zabbix.

Os CSVs atuais usam 14 features numéricas e uma coluna `label` (0 = benigno,
1 = brute force). O extrator lê o PCAP em streaming, agrupa os pacotes por
conexão bidirecional e aplica timeout de inatividade de 30 segundos, além de
considerar flags TCP de encerramento.

### Coleta

No monitor, inicie a captura (o argumento de duração aceita `1h`, `2h`, `5h`
ou segundos):

```bash
bash script/01_coleta/capture_traffic.sh 60 eth2 teste
```

Em outro terminal, gere tráfego legítimo:

```bash
vagrant ssh cliente_externo
cd /vagrant
bash script/01_coleta/traffic_generator_legitimo.sh 60
```

Para gerar o tráfego de brute force controlado dentro deste laboratório:

```bash
bash script/01_coleta/traffic_generator_malicioso.sh 60
```

Execute os geradores somente contra o servidor isolado do laboratório. A
captura é salva em `/vagrant/datasets/`.

### Extrair e combinar features

Exemplo para uma captura legítima:

```bash
python3 script/02_processamento/extract_features.py \
  --pcap datasets/trafego_legitimo_60_*.pcap \
  --output datasets/legitimo_features.csv \
  --label 0
```

Repita para uma captura de brute force, mudando o padrão, a saída e o rótulo
para `1`. Depois, combine os CSVs:

```bash
python3 script/02_processamento/merge_labeled_datasets.py \
  --legitimo datasets/*legitimo*_features*.csv \
  --malicioso datasets/*bruteforce*_features*.csv \
  --saida datasets/dataset_final_tcc.csv
```

Confira os arquivos passados ao merge. Os padrões glob podem incluir capturas
antigas ou datasets que não pertencem ao mesmo experimento. O merge força o
rótulo indicado por cada argumento e não valida compatibilidade de colunas,
duplicatas ou origem das amostras.

## Comparar as candidatas

O script `gerar_metricas_modelos.py` treina cada classificador individualmente
e inclui Decision Tree e Regressão Logística, além de outros modelos
comparativos. Ele salva um CSV; não escolhe automaticamente o modelo final.
Use uma saída separada para preservar relatórios anteriores:

```bash
python3 script/03_treinamento/gerar_metricas_modelos.py \
  --dataset datasets/dataset_final_tcc.csv \
  --saida documentos/resultados_comparativo/relatorio_modelos_candidatos.csv \
  --duracao-ids 8
```

Para criar gráficos em uma pasta independente:

```bash
python3 script/03_treinamento/gerar_graficos_metricas.py \
  --csv documentos/resultados_comparativo/relatorio_modelos_candidatos.csv \
  --saida documentos/resultados_comparativo/candidatos
```

## IDS separados por algoritmo

Há duas implementações independentes, cada uma com treinador, detector,
runtime, testes e README próprios:

- `script/decision_tree/`: IDS Decision Tree.
- `script/regressao_logistica/`: IDS Regressão Logística.

Treine cada modelo de forma independente:

```bash
python3 -m script.decision_tree.treinar_modelo \
  --dataset datasets/dataset_final_tcc.csv

python3 -m script.regressao_logistica.treinar_modelo \
  --dataset datasets/dataset_final_tcc.csv
```

Cada comando salva `model.joblib` dentro da pasta do respectivo algoritmo. O
artefato da Regressão Logística inclui o `StandardScaler` e o classificador.

Execute apenas um detector por vez, selecionando o algoritmo que deseja testar:

```bash
sudo python3 -m script.decision_tree.detectar_ids --interface eth2
```

ou:

```bash
sudo python3 -m script.regressao_logistica.detectar_ids --interface eth2
```

Cada pasta mantém sua própria cópia do runtime e dos testes. Isso torna as
implementações autocontidas, mas alterações no fluxo ou nas features precisam
ser aplicadas e testadas nas duas pastas. Documente instruções e resultados no
README correspondente. O arquivo legado
`script/04_monitoramento/ids_detector.py` ainda está no projeto; para os novos
testes, use os entrypoints separados acima.

Para comparar os dois modelos na mesma amostra rotulada e enviar uma única
notificação de teste ao Zabbix, sem gerar tráfego SSH:

```bash
python3 -m script.simular_notificacao
```

O simulador procura uma amostra `label=1` que pelo menos um modelo classifique
como maliciosa e inclui as duas previsões na mensagem. Ele valida a inferência
nessa amostra e a integração com o Zabbix, mas não testa a captura ao vivo; se
usar o mesmo CSV do treinamento, também não é uma avaliação independente.

O `relatorio_modelos_ids.csv` já existente é um resultado de comparação, não
uma seleção final. Naquele teste, Decision Tree e Regressão Logística tiveram
F1 de 0,8999 e 0,8995, respectivamente. Esses valores são preliminares:
o dataset tem muitas features repetidas e a divisão aleatória de treino/teste
pode colocar observações idênticas nos dois conjuntos. Faça uma validação por
captura/sessão e controle de duplicatas antes de usar esses números como
evidência final.

As medições de CPU do script são do sistema inteiro. A memória reportada é o
RSS do processo, não o tamanho do arquivo do modelo. O tempo por fluxo é
estimado durante um loop de inferência em lotes e não representa, sozinho, a
latência completa do IDS capturando tráfego real. Registre versões das
dependências e recursos da VM ao comparar execuções.

## Captura e alertas

Os dois IDS novos capturam IPv4/TCP relacionado à porta 22, combinam as duas
direções da conexão e calculam as features em comum. Um fluxo é classificado no
RST, após dois FINs, depois de 30 segundos sem tráfego ou quando o processo é
encerrado. Os testes estão em `tests/` dentro de cada pasta de algoritmo.

O envio usa `zabbix_sender`. O playbook instala e inicia os serviços do Zabbix,
mas a criação do host, do item trapper `ids.ssh_bruteforce` e da trigger precisa
ser configurada/verificada no Zabbix. Falhas do comando são registradas no
terminal.

Treine e inicie somente o algoritmo que deseja testar. Não execute os
geradores de tráfego nem os IDS fora do laboratório sem autorização.

## Scripts principais

- `01_coleta/`: captura PCAP e gera tráfego de laboratório.
- `02_processamento/`: extrai features e mescla datasets.
- `03_treinamento/`: treina, compara e gera gráficos dos modelos.
- `04_monitoramento/`: IDS em tempo real.
- `pipeline_completo.sh`: menu de orquestração do pipeline; algumas opções
  antigas de comparação temporal dependem de CSVs que não são gerados pelo
  fluxo padrão. A comparação de coletas de 1h, 2h e 5h foi descartada porque
  o volume de fluxos maliciosos ficou desbalanceado em relação ao benigno.
  As durações continuam aceitas pelos scripts para uso operacional, não como
  cenários do plano experimental atual.

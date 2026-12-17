# IDS com Decision Tree

Esta pasta contém a implementação e a documentação do IDS que utiliza somente
Decision Tree. Ela não combina previsões com Regressão Logística.

## Treinar

Execute na raiz do repositório, ou na VM monitor em `/vagrant`:

```bash
python3 -m script.decision_tree.treinar_modelo \
  --dataset datasets/dataset_final_tcc.csv
```

O modelo será salvo em `script/decision_tree/model.joblib`. O treinamento
usa o conjunto completo informado. Para métricas de validação, use o comparador
de modelos com um protocolo de teste separado; o artefato gerado aqui é para
inferência.

## Simular uma notificação

O simulador comum avalia Decision Tree e Regressão Logística na mesma amostra
e envia uma única notificação ao Zabbix, sem gerar tráfego SSH. Execute-o na
raiz do projeto:

```bash
python3 -m script.simular_notificacao
```

Ele procura uma amostra `label=1` que pelo menos um modelo classifique como
maliciosa. Isso testa a previsão nessa amostra e o envio de uma mensagem
identificada como simulação; não testa captura de pacotes nem generalização.

## Executar

```bash
sudo python3 -m script.decision_tree.detectar_ids \
  --interface eth2
```

Para especificar outro modelo ou opções de Zabbix:

```bash
sudo python3 -m script.decision_tree.detectar_ids \
  --interface eth2 \
  --model script/decision_tree/model.joblib \
  --zabbix 127.0.0.1 \
  --zabbix-host monitor \
  --zabbix-item ids.ssh_bruteforce
```

## Funcionamento específico

O classificador é uma árvore CART com critério Gini, profundidade máxima 6,
`min_samples_split=5` e `min_samples_leaf=3`. Ela percorre testes sobre as
features até uma folha que prevê 0 (benigno) ou 1 (brute force).

## Runtime e testes

O fluxo de pacotes, o cálculo das features e o envio de alertas ficam em
`script/decision_tree/runtime/`. Os testes estão em
`script/decision_tree/tests/`. Execute os testes com:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s script/decision_tree/tests -p 'testar_*.py' -v
```

O runtime agrega as duas direções de uma conexão SSH e classifica no
encerramento (RST ou dois FINs), após 30 segundos sem tráfego ou ao encerrar o
processo. O comportamento é equivalente ao outro IDS, mas o código e os testes
são cópias independentes em `script/regressao_logistica/`; alterações em um
algoritmo não atualizam automaticamente o outro.

O Zabbix precisa ter um host, um item trapper e uma trigger compatíveis com as
opções informadas. O runtime registra erros de envio no terminal.

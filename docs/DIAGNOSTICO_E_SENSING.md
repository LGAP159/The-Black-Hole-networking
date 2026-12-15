# Diagnóstico de falhas e observação adaptativa

## Hipóteses do diagnóstico

Em cada passo, o protótipo compara hipóteses candidatas:

- rede sem falha específica;
- falha de um nó;
- falha de serviço compartilhada numa região;
- falha de um enlace;
- falha de um agente ou de seu caminho de retorno ao núcleo.

Para cada hipótese \(H_j\), combina um prior e a verossimilhança de observações de sondagem, ausência de resultado no prazo e heartbeat:

\[
P(H_j\mid E)\propto P(E\mid H_j)P(H_j)
\]

As saídas são um ranking com posterior, escopo e alvo. O ranking permite que hipóteses de agente e de enlace de retorno permaneçam próximas quando os sintomas não as distinguem. Correlação observada e maior posterior não são prova causal.

### Limites do modelo atual

- O estimador de diagnóstico considera uma falha dominante por passo.
- Os priors dividem uma massa configurada entre as hipóteses candidatas; não foram calibrados.
- A verossimilhança usa perda de sondagem, probabilidade de resposta sob falha, atraso e heartbeats configurados.
- Hipóteses de falhas simultâneas, parâmetros dependentes de dados e redes bayesianas dinâmicas ainda não estão implementadas.
- Top-1, top-3 e posterior médio da hipótese injetada são métricas sintéticas de avaliação, não evidência de operação em redes reais.

## Política de sondagem adaptativa

O estado de cada nó é aproximado por uma variável binária: alcançável ou indisponível. A política estima a entropia atual \(H(X)\) e a entropia esperada após uma resposta ou timeout:

\[
IG(a)=H(X)-\mathbb{E}[H(X\mid Y_a)]
\]

Para uma ação \(a\), o valor de seleção é:

\[
U(a)=\frac{IG(a)\cdot w_{criticidade}}{1+\sum_{e\in caminho(a)} custo(e)}
\]

Com um orçamento fixo por passo, `adaptive` seleciona as ações com maior utilidade estimada. `periodic` percorre pares agente-nó numa ordem cíclica. Ambas respeitam o mesmo número de sondagens no benchmark.

Essa implementação é uma estratégia gulosa de uma etapa. Ela não planeja vários passos à frente nem inclui valor de informação sobre hipóteses de falha de enlace no cálculo de utilidade.

## Benchmark

`run_benchmark` executa ambas as estratégias para os mesmos valores de seed e configuração. Cada métrica é agregada por média, desvio padrão e intervalo normal aproximado de 95%; diferenças são pareadas por seed.

O relatório inclui:

- precisão, recall e F1 para indisponibilidade;
- taxa de falso alarme e taxa de desconhecidos;
- cobertura direta e incerteza final do HOC;
- custo dos caminhos sondados;
- acerto top-1/top-3 e posterior da hipótese injetada.

Uma conclusão deve considerar o orçamento de sondagem, as sementes, a configuração, o cenário e a limitação do intervalo aproximado. Resultados de um cenário sintético não se generalizam automaticamente para redes reais.

O relatório de referência [`RESULTADOS_BENCHMARK.md`](RESULTADOS_BENCHMARK.md) mostra também uma limitação observada: a sondagem adaptativa melhorou o ranking da causa injetada, mas reduziu cobertura direta e aumentou estados desconhecidos. As métricas de precisão e recall avaliam classificação de **nós indisponíveis**; não medem diretamente detecção de enlaces nem acerto do diagnóstico de causa. Para falha de enlace, use as métricas top-k do diagnóstico em conjunto com cobertura e estados desconhecidos.

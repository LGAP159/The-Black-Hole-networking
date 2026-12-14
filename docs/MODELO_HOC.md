# Modelo inicial do Horizonte de Observabilidade Computacional

## Escopo

O Horizonte de Observabilidade Computacional (HOC) descreve quanta evidência recente o sistema possui sobre os nós já registrados. Ele é operacional e temporal: depende dos mecanismos de observação, da janela analisada e dos recursos disponíveis. Não é uma fronteira física e não identifica, por si só, se um nó desconhecido existe.

O primeiro simulador usa uma lista de nós conhecidos agrupados em regiões. Ele ainda não representa enlaces individuais, caminhos alternativos ou uma topologia completa de grafo.

## Vocabulário epistemológico

Uma observação é um registro direto de uma tentativa feita por um agente:

\[
o=(id_{nó}, id_{agente}, t_{observação}, t_{recebimento}, resposta)
\]

Uma ausência de resposta é uma observação sobre a tentativa. Ela não confirma que o nó está desligado.

O estimador produz um estado epistemológico separado:

- **Observado:** uma resposta foi recebida no passo atual; confirma alcance naquele instante.
- **Inferido:** evidências negativas de agentes distintos ultrapassam o limiar probabilístico configurado.
- **Desconhecido:** a evidência é ausente, antiga, conflitante ou insuficiente.

As estimativas guardam a probabilidade de indisponibilidade e os IDs das observações usadas. A causa de uma indisponibilidade permanece desconhecida.

## Linha de base bayesiana

Para a hipótese (D) de indisponibilidade, o protótipo parte de uma probabilidade prévia \(P(D)\). Para cada agente, utiliza no máximo sua observação mais recente da janela:

\[
P(D\mid E)=\frac{P(E\mid D)P(D)}{P(E\mid D)P(D)+P(E\mid \neg D)P(\neg D)}
\]

O modelo usa a taxa de perda configurada como \(P(\text{sem resposta}\mid\text{disponível})\) e um parâmetro explícito para \(P(\text{resposta}\mid D)\). Uma indisponibilidade só é inferida se a probabilidade posterior superar o limiar e houver evidência de pelo menos dois agentes distintos.

Essa linha de base assume domínios de falha independentes para agentes distintos. Falhas de infraestrutura compartilhadas violam essa hipótese; por isso, perdas sincronizadas numa região geram um **candidato a evento compartilhado** e seus timeouts não são usados para declarar cada nó indisponível. O rótulo do evento indica correlação, não causalidade.

Os parâmetros ainda são conhecidos pelo simulador e não foram calibrados com dados externos. Os resultados devem ser interpretados como comportamento do modelo sintético.

## Zonas do HOC

Para uma janela de frescor de \(W\) passos:

- **Dentro:** há resposta direta recebida e observada no passo atual.
- **Fronteira:** existe evidência na janela, mas não uma resposta direta atual que sustente uma afirmação atual.
- **Fora:** não existe evidência utilizável na janela para um nó registrado.

“Fora” descreve a relação entre o nó registrado e os mecanismos de observação naquele período; não equivale a “inexistente” nem a “desligado”.

## Indicadores apresentados em separado

Seja \(V\) o conjunto de nós registrados, \(N=|V|\), e \(I_t\) o conjunto de nós dentro do HOC no passo \(t\).

### Cobertura direta

\[
C_t=\frac{|I_t|}{N}
\]

Esta medida considera resposta direta atual; ela não resume inferências.

### Frescor médio

Para cada nó \(i\), seja \(a_i(t)\) a idade da última resposta direta recebida. Sem resposta, o valor do nó é zero:

\[
F_t=\frac{1}{N}\sum_{i\in V}\max\left(0,1-\frac{a_i(t)}{W+1}\right)
\]

### Confiança média

A média da confiança associada às classificações por nó. No protótipo, respostas atuais recebem confiança 1; inferências usam sua probabilidade posterior; estados desconhecidos recebem 0,5. Esse indicador deve ser lido junto das frações de classes e da incerteza.

### Incerteza normalizada

Para cada nó com probabilidade posterior \(p_i\) de indisponibilidade, usa-se a entropia binária:

\[
H_i=-p_i\log_2 p_i-(1-p_i)\log_2(1-p_i),\qquad U_t=\frac{1}{N}\sum_{i\in V}H_i
\]

\(U_t\) varia de zero a um bit por nó. O sistema apresenta \(U_t\) separado de cobertura, frescor e confiança; não existe ainda um índice agregado ponderado.

### Custo

O relatório também registra sondagens geradas, mensagens recebidas, registros ainda no buffer e observações descartadas por limite de buffer. Esses valores permitem relacionar observabilidade e uso de recursos.

## Avaliação

O simulador mantém a verdade de referência fora da função de estimação. As métricas de precisão, recall, F1, falso alarme e abstenção comparam estimativas à alcançabilidade de referência do cenário. Um estado desconhecido conta como não detectado no recall e aparece também na taxa de abstenção.

Os resultados não demonstram validade em redes reais. A próxima etapa científica é variar topologia e dependências de enlace, calibrar as probabilidades, comparar estratégias sob o mesmo orçamento e relatar intervalos de confiança entre sementes.

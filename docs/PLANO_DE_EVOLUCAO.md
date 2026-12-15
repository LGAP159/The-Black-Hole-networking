# Plano de evolução

## Pergunta que orienta o projeto

**Quais são os limites da observabilidade em uma rede distribuída quando informação, tempo, comunicação e recursos são finitos?**

O objetivo não é apenas descobrir dispositivos. O sistema deve reconstruir o que consegue saber, indicar de onde veio cada afirmação e preservar como desconhecido o que as evidências não sustentam.

## Escopo do primeiro MVP

Construir um experimento reproduzível em uma rede simulada. O simulador conhece o estado verdadeiro dos nós; o mecanismo de observação não recebe esse estado diretamente. Ele só recebe respostas, ausências de resposta, horários e relações configuradas na topologia.

### Cenário inicial

- Uma topologia pequena de nós e conexões, definida em configuração.
- Estados de nó que mudam ao longo do tempo, incluindo indisponibilidade temporária.
- Um canal de observação com probabilidade configurável de perda e atraso.
- Uma semente aleatória registrada para repetir o cenário.
- Um arquivo de resultados com estado verdadeiro, evidências recebidas e estimativas produzidas.

O MVP não fará varredura de portas, descoberta em redes de terceiros nem dependerá de serviços externos.

## Modelo de informação

Cada afirmação sobre um nó deve carregar, no mínimo, identificador, horário, origem, tipo de evidência e estado epistemológico:

| Classe | Significado | Exemplo |
| --- | --- | --- |
| Observado | Evidência direta recebida pelo sistema | Resposta recebida do nó `N-04` às 10:00:02 |
| Inferido | Estimativa derivada de evidências; deve carregar método e incerteza | Possível indisponibilidade, confiança estimada em 0,72 |
| Desconhecido | Evidência insuficiente ou contraditória | Nenhuma resposta recente; estado atual não confirmado |

O estado verdadeiro da simulação serve apenas para avaliar os resultados. Ele não deve vazar para a entrada do método de inferência.

## Hipóteses experimentais iniciais

1. Aumentar a perda de mensagens reduz a cobertura de observação direta.
2. Histórico e relações da topologia podem melhorar estimativas em certos cenários, mas também podem propagar erros.
3. Mais sondagens podem melhorar a observabilidade, com custo maior de comunicação e processamento.
4. Preservar o estado como desconhecido pode reduzir falsos diagnósticos quando não há evidência suficiente.

Essas são hipóteses a avaliar, não resultados já demonstrados.

## Métricas

- **Cobertura direta:** fração dos nós com observação direta dentro da janela definida.
- **Qualidade de reconstrução:** precisão, recall e F1 para estados que o experimento permite classificar.
- **Falso estado confirmado:** fração de nós marcados como online/offline incorretamente, separada das estimativas desconhecidas.
- **Atraso de detecção:** tempo entre uma mudança simulada e a primeira identificação sustentada por evidência.
- **Incerteza e cobertura:** proporção de estimativas emitidas e sua qualidade; não premiar um método por adivinhar todos os estados.
- **Custo:** quantidade de sondagens/mensagens e tempo de processamento por experimento.

Os resultados devem ser comparados sob a mesma topologia, estados, semente e orçamento de sondagens. Métricas e janelas temporais precisam ser documentadas para que a comparação seja interpretável.

## Arquitetura incremental

Começar com poucos módulos claros; separá-los quando houver responsabilidades reais e necessidade de avaliação independente:

1. **Simulator:** estado oculto, topologia e cenários de falha.
2. **Observation channel:** respostas, perda, atraso e custo de sondagem.
3. **Evidence registry:** histórico imutável de observações e procedência.
4. **State estimator:** saída observado/inferido/desconhecido, método e incerteza.
5. **Experiment runner:** configuração, semente, métricas e artefatos reproduzíveis.
6. **Storage e visualização:** entram quando o volume ou a análise justificar persistência e painel.
7. **Network adapter:** possível extensão opt-in para ambientes autorizados, separada do simulador.

Os onze módulos descritos na diretriz central são uma visão de evolução. Não é necessário criar onze serviços ou pacotes vazios no primeiro MVP.

## Etapas

### Etapa 0 — Base fiel ao estado atual

- Corrigir a documentação para corresponder ao código existente.
- Distinguir claramente o protótipo TCP local da plataforma de observabilidade pretendida.
- Registrar ambiente, comando de execução e limitações.

### Etapa 1 — Experimento simulado

- Definir esquema de topologia e estado verdadeiro.
- Simular canal com perda, atraso e orçamento de observação.
- Repetir experimentos com semente fixa e salvar entradas e saídas.

### Etapa 2 — Observações e estimativas

- Registrar cada observação com horário e origem.
- Manter estados observado, inferido e desconhecido separados.
- Implementar uma regra de referência simples antes de modelos mais complexos.

### Etapa 3 — Avaliação

- Calcular as métricas acima por cenário e orçamento.
- Comparar a regra de referência com abordagens baseadas em histórico/topologia.
- Relatar falhas, incerteza, limites e custos; não afirmar validade fora dos cenários avaliados.

### Etapa 4 — Investigação interativa

- Adicionar visualização temporal de topologia, observações e inferências.
- Permitir reproduzir um incidente e inspecionar a cadeia de evidências.
- Considerar uma integração real apenas com escopo autorizado e controles claros.

## Critérios de aceite do primeiro MVP

- O mesmo arquivo de configuração e semente reproduzem o mesmo cenário.
- Cada inferência aponta para suas evidências e método.
- Nenhuma resposta, isoladamente, é registrada como prova de inexistência do nó.
- O sistema distingue cobertura, acerto e abstenção por estado desconhecido.
- O relatório inclui custo de observação e limitações do cenário.
- A execução padrão usa apenas a rede simulada.

## Limitações conhecidas do protótipo atual

- O servidor mantém mensagens somente em memória.
- O cliente e o servidor usam `127.0.0.1`; não formam uma rede distribuída real.
- `r_factor` gera um atraso de demonstração baseado em uma fórmula de dilatação temporal simplificada; não modela latência real.
- Não há esquema validado para mensagens, autenticação, controle de tamanho, histórico persistente ou estimador de estado.
- O README antigo anunciava varredura ARP que não está implementada nos arquivos atuais.

## Critério para adicionar tecnologia

Adicionar banco, interface, aprendizado de máquina ou integração com redes reais somente quando uma pergunta experimental ou necessidade operacional exigir essa tecnologia. A complexidade deve contribuir para observabilidade mensurável, reprodutibilidade ou análise — não apenas ampliar a lista de ferramentas.

## Implementação atual

O pacote `black_hole_networking` agora contém:

- famílias regionais chain, ring, star e mesh, grau de acoplamento de observadores configurável e relógio inteiro simulado;
- cenários de falha de nó, enlace, agente, partição regional, falha correlacionada, alternância intermitente e falhas simultâneas para red-team;
- orçamento por contagem de sondagens e teto opcional de custo de caminho por passo;
- distinção de avaliação entre alcançabilidade ao núcleo e disponibilidade do serviço, explicitando que a estimativa probabilística atual é de alcançabilidade;
- proveniência com versão do modelo, commit, fingerprint do código local, seed, hashes e ambiente;
- métricas de calibração (Brier, log loss e ECE), risco de abstenção e atraso de percepção;
- E13 com varredura pareada de tamanhos, orçamentos de sondagem/custo, perdas, atraso, topologia, acoplamento, estimadores Bayes/HMM e políticas periódica/adaptativa/dependency-aware; inclui resultados brutos, diferenças pareadas por permutação/Holm e heurística de joelho;
- red-team de desvio de prior, atrasos/expiração, acoplamento, intermitência e falhas simultâneas;
- legado TCP isolado em `legacy/` e 20 testes unitários.

Limitações deliberadas antes da interface: as topologias são famílias regionais geradas, não grafos arbitrários; a dependência é um parâmetro agregado e não uma matriz derivada das interseções de enlaces; falhas simultâneas existem como cenário adversarial, mas o diagnóstico causal ainda ranqueia uma falha dominante; o HMM binário é uma linha de base sem aprendizado/calibração externa; os intervalos de médias continuam normais aproximados. Disponibilidade de serviço é avaliada contra a verdade separadamente, mas o estimador probabilístico atual ainda estima alcançabilidade, não disponibilidade isolada.

## Direção de interface

O conceito visual **Black Hole Observatory** está especificado em [`DIRETRIZES_VISUAIS.md`](DIRETRIZES_VISUAIS.md). A primeira entrega agora inclui cena 3D e alternativa 2D, replay do contrato JSON, inspeção de evidências e servidor local para abrir no navegador. O visualizador separa HOC de estado epistemológico e não executa inferência.

## Próximas etapas

1. **Próxima mudança planejada:** avaliar a primeira entrega visual com usuários e acrescentar séries temporais comparáveis de HOC, entropia e atividade de sondagem; então decidir se o Simulation Lab vale o escopo.
2. Antes de qualquer conclusão científica, executar o E13 com dezenas de sementes por célula e publicar os parâmetros/resultados junto dos artefatos.
3. Em uma fase de pesquisa posterior, avaliar grafos arbitrários/dinâmicos, dependência por interseção real de enlaces, diagnóstico de múltiplas falhas e estimativa isolada de disponibilidade de serviço.
4. Considerar banco de dados, agentes reais e integração com SpaceOps somente após a validação do simulador.

## E13 — Observability Limit Study

### Pergunta de pesquisa

Para uma topologia, dinâmica de falhas, latência/perda de retorno e orçamento de sondagem definidos, em que condições a incerteza residual ou a abstenção deixam de cair mesmo quando a política de sondagem melhora?

O E13 procura limites condicionados ao modelo, não um limite universal. A primeira execução deve usar a topologia regional existente e variar orçamento, perda de sondagem, perda do enlace ao núcleo, atraso e estratégia. Etapas seguintes ampliarão a matriz para topologias redundantes e dependência explícita entre observadores.

### Hipóteses

1. Há um ponto de ruptura em que o atraso de percepção se aproxima da escala temporal das falhas e a evidência recebida deixa de representar o estado atual.
2. Agentes com caminhos ou gateways compartilhados produzem retornos decrescentes ao aumentar o orçamento.
3. A política adaptativa ajuda principalmente com orçamento intermediário; sob opacidade estrutural, as políticas convergem para um piso de incerteza.

### Métricas mínimas

Relatar em separado cobertura inside/frontier/outside, taxa de abstenção, frescor, atraso de percepção das evidências usadas, entropia residual, custo de sondagem e qualidade probabilística (Brier, log loss e ECE). Não combinar essas dimensões em um único índice.

### Fases de implementação e aceite

1. **Instrumentação reproduzível:** concluída; reexecuções têm teste de igualdade de `result_hash` e metadados incluem fingerprint do código.
2. **Varredura E13 de linha de base:** runner concluído, incluindo tamanho, famílias regionais, acoplamento, perda, atraso, orçamento e Bayes/HMM. A execução científica completa com dezenas de sementes ainda precisa ser gerada antes de publicar resultados.
3. **Contratos e falsificação:** concluídos para invariantes implementáveis no simulador; red-team cobre atraso/expiração, prior shift, intermitência, dependência e cenário multi-fault. Diagnóstico de causa múltipla permanece limitação do modelo.
4. **Topologias e dependência:** concluídas para as famílias regionais e acoplamento sintético; grafos dinâmicos e dependência derivada das rotas permanecem pesquisa futura.
5. **Curadoria:** mover o protótipo TCP para `legacy/`, atualizar referências e preservar comandos documentados do simulador atual. Esta movimentação já foi aplicada.

O E13 inicial não deve alegar limites teóricos: ele estima fronteiras empíricas para as famílias de topologia, falhas e parâmetros efetivamente avaliados. O gerador já oferece chain, ring, star e mesh entre gateways regionais; a estrutura local ainda é uma estrela e não há topologia arbitrária nem acoplamento de falhas parametrizado.

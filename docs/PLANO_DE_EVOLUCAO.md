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

- grafo sintético explícito com nós, enlaces locais, gateways regionais e backbone;
- agentes em regiões distintas, paths para alvos e núcleo, heartbeats e buffers;
- injeção de indisponibilidade de nó, enlace, agente, partição regional e falhas correlacionadas;
- estado de referência separado das observações recebidas e do estimador;
- ranking bayesiano de falha única entre nó, região, enlace e agente/enlace de retorno;
- políticas de sondagem periódica e adaptativa, com orçamento igual e utilidade baseada em ganho esperado de entropia por custo;
- benchmark pareado por sementes, com intervalo de 95% aproximado e métricas de diagnóstico/observabilidade;
- HOC multidimensional, rastro JSON e timeline que preserva sondagem, observação e recebimento para replay;
- oito testes unitários para repetibilidade, inferência, partição, topologia, orçamento adaptativo, hipótese de falha de agente e benchmark.

Limitações: o grafo ainda é gerado por uma topologia simples de estrelas regionais com backbone em cadeia; não há rotas redundantes, entrada/saída dinâmica de nós, topologia configurável, falhas múltiplas no diagnóstico ou agentes executados em processos separados. Os parâmetros probabilísticos são hipóteses do simulador e não foram calibrados com dados externos. O diagnóstico é uma linha de base de falha única, não prova causalidade.

## Direção de interface

O conceito visual **Black Hole Observatory** está especificado em [`DIRETRIZES_VISUAIS.md`](DIRETRIZES_VISUAIS.md). O JSON agora fornece nós, enlaces, caminhos, estados de enlaces, sondagens, heartbeats, observações recebidas, diagnósticos e métricas temporais. Esses campos sustentam grafo e replay 3D sem inventar conexões. A visualização deve continuar separando cobertura, frescor, confiança e incerteza.

## Próximas etapas

1. Permitir topologias configuráveis, rotas alternativas e mudanças de membros ao longo do tempo.
2. Modelar e calibrar falhas compartilhadas e simultâneas; avaliar calibração posterior além do acerto top-1.
3. Fazer varredura de sementes, perdas, latências, orçamentos e tamanhos de rede antes de publicar conclusões do benchmark.
4. Implementar a animação 3D e o replay consumindo o `timeline` JSON, com uma visualização 2D acessível e movimento reduzido.
5. Considerar banco de dados, agentes reais e integração com SpaceOps após a avaliação do simulador.

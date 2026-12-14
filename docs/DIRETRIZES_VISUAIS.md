# Diretrizes visuais — Black Hole Observatory

Este documento registra a direção de interface solicitada para a etapa visual do projeto. A interface deve tornar os experimentos compreensíveis e investigáveis; animações decorativas sem relação com dados não fazem parte do objetivo.

## Princípios de representação

1. Toda animação corresponde a uma observação, entrega, perda, inferência ou mudança de estado registrada.
2. Cobertura, frescor, confiança e incerteza têm indicadores independentes; o tamanho do horizonte não pode fingir que são uma única grandeza.
3. Resposta observada, estado inferido e desconhecido usam rótulo textual e forma/estilo distintos. Cor nunca é o único canal de informação.
4. Um timeout não faz um nó desaparecer. Uma partição de observação deve aparecer como fluxo interrompido ou evidência ausente, com o nó ainda visível quando ele já é conhecido.
5. Relações correlacionadas aparecem como hipótese. Só relações confirmadas recebem aparência de vínculo confirmado; o sistema não desenha causalidade sem evidência.
6. Toda visualização temporal pode ser pausada e reproduzida. Deve existir modo de movimento reduzido ou animação desativada.

## Modelo visual central

- **Universo:** nós conhecidos, regiões e relações de topologia disponíveis.
- **Horizonte:** fronteira operacional calculada a partir das métricas atuais de observabilidade. A legenda mostra os valores usados e o horário da atualização.
- **Núcleo:** estado do processamento, agentes conectados, eventos recebidos e limitações ativas.

O desenho deve comunicar cobertura direta com uma dimensão visual própria; frescor, confiança e incerteza usam escalas separadas. O HOC do primeiro MVP é vetorial: ainda não há um raio ou índice único que justifique redimensionar uma esfera.

## Primeira entrega visual: 2D sincronizada com o experimento

### Network Universe

- Grafo 2D de nós e enlaces reais da topologia modelada.
- Agentes e núcleo identificados separadamente dos dispositivos observados.
- Fluxo animado somente quando há evento de comunicação no rastro.
- Perda e atraso representados pela interrupção ou tempo do fluxo; nós não somem por falta de resposta.
- Descoberta e investigação podem destacar um nó, região ou caminho.

### Horizonte e estado dos nós

- `observed`: resposta recente direta, com horário da última evidência.
- `inferred`: estilo visual distinto e confiança exibida.
- `unknown`: nó permanece presente, com sinal de incerteza e motivo da falta de evidência.
- O estado fora do HOC significa “sem evidência utilizável na janela”, nunca “inexistente”.
- Qualquer transição do horizonte é derivada de `horizon_metrics` do experimento.

### Replay temporal

Controles: iniciar, pausar, passo anterior, próximo evento, velocidade e seleção de instante. O replay usa `observed_step` e `received_step` para distinguir quando o evento ocorreu de quando chegou ao núcleo. A comparação antes/depois de falhas mostra observações, estimativas e indicadores do mesmo experimento.

### Gráficos científicos

Exibir ao longo do tempo cobertura direta, nós observados/inferidos/desconhecidos, frescor, incerteza, sondagens e mensagens recebidas. O mapa de calor deve mostrar valores numéricos e uma legenda; a entropia deve poder ser comparada antes/depois de uma observação.

### Inspeção e justificativa

Ao selecionar um nó, mostrar:

- última observação e idade;
- agente e origem da evidência;
- classe epistemológica e estimativa;
- probabilidade/entropia, quando disponíveis;
- IDs das observações utilizadas;
- eventos compartilhados próximos, rotulados como correlação ou hipótese.

## Simulação interativa

Uma área **Simulation Lab** deve permitir configurar nós, agentes, taxa de perda, atraso, limite de buffer, semente e cenário de falha. A prévia mostra a configuração; a execução deve produzir um artefato reproduzível e alimentar o mesmo replay, grafo e gráficos. A UI não deve prometer controles que não alteram realmente a configuração do simulador.

## Ordem de implementação visual

1. Visualização 2D do grafo e status observado/inferido/desconhecido.
2. Replay temporal ligado ao rastro de eventos.
3. Horizonte dinâmico e séries temporais dos indicadores do HOC.
4. Mapa de incerteza e painel de entropia.
5. Simulation Lab e comparação de execuções.
6. Grafo de hipóteses de falha e propagação, com correlação separada de causalidade.
7. 3D/WebGL apenas se estudos de uso mostrarem que acrescenta compreensão em relação ao 2D.

## Contrato com o backend

A interface deve consumir os campos produzidos pelo simulador: configuração e semente, nós/agentes, observações (`observed_step`, `received_step`, `responded`), estimativas, métricas do HOC e candidatos a evento correlacionado. Se a interface precisar de enlaces ou caminho de pacote, o modelo de rede deverá fornecê-los explicitamente; a UI não deve inventar arestas.

## Escolha de tecnologias

As bibliotecas serão escolhidas quando a interface for implementada. Para o primeiro protótipo 2D, usar uma única biblioteca de grafo e uma biblioteca de gráficos, com atualizações por replay local do JSON. WebSocket e renderização 3D podem entrar quando houver uma necessidade medida de operação ao vivo ou escala visual.

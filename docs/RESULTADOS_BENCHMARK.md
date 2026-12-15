# Resultado de referência: falha no backbone

Este relatório registra uma execução reproduzível do protótipo para servir de ponto de comparação durante as próximas mudanças. Os resultados são de dados sintéticos e não representam desempenho numa rede real.

## Configuração

- Cenário: falha do enlace de backbone `region-00`–`region-01`.
- Topologia: 12 nós e 3 agentes.
- Duração: 30 passos; falha ativa dos passos 10 a 15.
- Perda de sondagem: 10%; perda do enlace dos agentes ao núcleo: 2%; atraso máximo: 1 passo.
- Sementes pareadas: 100–119 (20 por política).
- Orçamento: mesmo número de sondagens por passo para `periodic` e `adaptive`.
- Artefato completo: [`link-outage-20-seeds.json`](../experiments/benchmarks/link-outage-20-seeds.json).

## Médias observadas

| Métrica | Periódica | Adaptativa |
| --- | ---: | ---: |
| Diagnóstico top-1 durante a falha | 96,7% | 100,0% |
| Diagnóstico top-3 durante a falha | 100,0% | 100,0% |
| Posterior médio da hipótese injetada | 73,6% | 92,9% |
| Cobertura direta final | 45,8% | 29,6% |
| Nós classificados como desconhecidos | 61,0% | 73,4% |
| Custo acumulado dos caminhos | 1.270,0 | 1.147,1 |
| Precisão para classificar nó indisponível | 0,0% | 7,5% |
| Recall para classificar nó indisponível | 0,0% | 0,6% |

## Interpretação e limites

Neste caso, a sondagem adaptativa deu mais peso às áreas incertas e melhorou o ranking da falha injetada com menor custo de caminho. Ao mesmo tempo, terminou com menos cobertura direta e mais estados desconhecidos. O classificador atual frequentemente se abstém com `unknown` em vez de declarar um nó indisponível; por isso, o recall de indisponibilidade é muito baixo. Esse resultado deve orientar a próxima iteração: avaliar o ganho de informação sobre as hipóteses de causa e separar métricas de alcance, disponibilidade de nós e localização de falhas.

Os intervalos de 95% do JSON usam aproximação normal da média, são limitados ao domínio válido nas métricas proporcionais e são aproximados para apenas 20 sementes. Em particular, 100% top-1 neste conjunto não significa certeza sobre outras topologias, parâmetros ou redes reais. O modelo considera uma falha dominante e priors configurados, não calibrados.

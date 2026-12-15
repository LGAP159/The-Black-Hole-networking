# The Black Hole Networking

> Investigar até onde uma rede pode ser observada, o que pode ser inferido e quais informações continuam desconhecidas.

The Black Hole Networking é um projeto experimental sobre observabilidade parcial em sistemas distribuídos. Ele começa com cenários sintéticos para medir como perda, atraso e falhas afetam a reconstrução do estado de uma rede.

Os conceitos de buracos negros são **metáforas de organização**, não equivalências físicas. O núcleo representa processamento e inferência; o horizonte, a fronteira operacional de observabilidade; e a entropia, a incerteza sobre o estado estimado.

## Executar o experimento

Requisitos: Python 3.11 ou superior. O simulador usa somente a biblioteca padrão.

Na raiz do repositório, execute um cenário com falha de um dispositivo:

```powershell
python -m black_hole_networking --scenario link-outage --seed 7
```

Para salvar o rastro completo em JSON:

```powershell
python -m black_hole_networking --scenario region-partition --seed 7 --output experiments/results/region-partition.json
```

Os cenários disponíveis são `baseline`, `node-outage`, `link-outage`, `region-partition`, `correlated-outage` e `agent-outage`. Para executar a política adaptativa com um orçamento de seis sondagens por passo:

```powershell
python -m black_hole_networking --scenario node-outage --strategy adaptive --probe-budget 6 --seed 7
```

Para comparar sondagem periódica e adaptativa em 20 sementes pareadas e salvar as métricas:

```powershell
python -m black_hole_networking --scenario link-outage --benchmark-seeds 20 --seed 100 --output experiments/results/benchmark-link.json
```

O benchmark usa o mesmo número de sondagens por passo para as duas estratégias e compara sementes pareadas. Ele reporta intervalos normais aproximados de 95%, acerto top-1/top-3 do diagnóstico e posterior médio da hipótese injetada. Use várias dezenas de sementes para uma comparação mais informativa. Consulte as demais opções com:

```powershell
python -m black_hole_networking --help
```

Uma execução de referência com 20 sementes para falha no backbone está descrita em [`docs/RESULTADOS_BENCHMARK.md`](docs/RESULTADOS_BENCHMARK.md), com o JSON completo em [`experiments/benchmarks/link-outage-20-seeds.json`](experiments/benchmarks/link-outage-20-seeds.json). Nesse cenário, o diagnóstico top-1 ficou em 96,7% para sondagem periódica e 100% para adaptativa, enquanto a cobertura direta foi 45,8% e 29,6%, respectivamente. A adaptativa também teve menor custo de caminho. Isso mostra uma troca entre métricas; não demonstra que uma política é universalmente melhor.

O JSON de uma execução contém a configuração, grafo, caminhos, sondagens planejadas, observações entregues, heartbeats, verdade simulada usada apenas para avaliação, estimativas, diagnóstico por hipótese e uma linha temporal pronta para replay. A mesma configuração e semente reproduzem o mesmo rastro sintético. Tempos de execução da máquina não fazem parte do modelo.

## O que o primeiro simulador representa

- Grafo explícito: estrelas locais por região e backbone de gateways, com caminho planejado por agente.
- Agentes simulados em pontos distintos, domínios de falha, heartbeats e buffers quando perdem o enlace com o núcleo.
- Perda de sondagem, atraso de entrega e falhas intermitentes no enlace entre agentes e núcleo.
- Falhas de nó, enlace, agente, partição regional e indisponibilidade correlacionada de uma região.
- Separação entre disponibilidade real simulada, observações recebidas e estimativas do sistema.
- Classificações epistemológicas explícitas: `observed`, `inferred` e `unknown`.
- Diagnóstico bayesiano de falha única e candidato a evento compartilhado. O ranking indica hipóteses; não prova causa.
- Políticas de sondagem periódica e adaptativa, com seleção por ganho esperado de entropia por custo.

O grafo é sintético e usa uma topologia regional simples; não oferece topologias arbitrárias, enlaces redundantes ou rotas alternativas configuráveis. Os agentes rodam dentro do mesmo processo. Não há descoberta de dispositivos em uma rede real, autenticação de agentes, banco de dados ou painel visual nesta etapa.

## Horizonte de Observabilidade Computacional (HOC)

O HOC é apresentado como um conjunto de indicadores, sem condensar cobertura, atualidade, confiança e incerteza em um único número:

- **Dentro (`inside`):** houve resposta direta no passo atual.
- **Fronteira (`frontier`):** há evidência recente, mas ela é inferida, contraditória ou antiga.
- **Fora (`outside`):** não há evidência utilizável na janela configurada. Isso não significa que o nó inexista ou esteja desligado.
- **Cobertura direta:** fração de nós registrados dentro do HOC.
- **Frescor:** atualidade média das últimas respostas diretas.
- **Confiança média:** confiança epistemológica das classificações, separada de frescor.
- **Incerteza normalizada:** entropia binária média da probabilidade estimada de indisponibilidade.

O estimador de estado e o ranking de causa são linhas de base bayesianas com probabilidades configuradas e hipótese de falha dominante. O diagnóstico compara falha de nó, região, enlace e agente/enlace de retorno. Seus resultados dependem dessas hipóteses; não representam diagnóstico validado em redes reais.

## Experimentos e testes

O benchmark compara `periodic` e `adaptive` com sementes pareadas e orçamento igual. Ele reporta precisão, recall, F1, falsos alarmes, desconhecidos, cobertura, incerteza, custo dos caminhos e acerto top-1/top-3 do diagnóstico quando existe uma falha injetada.

As equações, hipóteses e limitações do diagnóstico e do active sensing estão em [`docs/DIAGNOSTICO_E_SENSING.md`](docs/DIAGNOSTICO_E_SENSING.md).

## Testes

Execute os testes unitários incluídos:

```powershell
python -m unittest discover -s tests
```

Os oito testes cobrem reprodutibilidade, inferência e abstenção, interrupções regionais, diagnóstico de enlace, ambiguidade entre falha de agente e enlace de retorno, limite de orçamento adaptativo e comparação pareada.

## Interface visual planejada

A próxima camada visual seguirá o conceito **Black Hole Observatory**: cena 3D e alternativa 2D, fluxos sincronizados às sondagens e observações, horizonte ligado à cobertura direta e replay temporal. O campo `timeline` distingue passo da sondagem, horário da observação e recebimento pelo núcleo. Nós inferidos e desconhecidos terão tratamentos distintos e justificativas inspecionáveis. O leiaute espacial servirá para visualização e não representa coordenadas físicas.

## Histórico do protótipo

Os arquivos de raiz `singularity.py`, `node.py`, `gravity_core.py` e `event_horizon.py` são o protótipo TCP local anterior. Eles não fazem ARP scan nem monitoramento de rede real; o atraso baseado em `r_factor` é demonstrativo. O novo simulador fica isolado no pacote `black_hole_networking`.

## Uso responsável

O simulador usa dados sintéticos e não sonda a rede do computador. Uma futura integração real deverá ser opcional, limitada a ambientes autorizados e registrar o impacto de cada observação.

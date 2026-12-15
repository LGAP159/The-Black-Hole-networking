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

Os cenários disponíveis são `baseline`, `node-outage`, `link-outage`, `region-partition`, `correlated-outage`, `agent-outage`, `intermittent-node-outage` e `multi-fault`. Os dois últimos servem para red-team: a falha intermitente alterna disponibilidade do nó durante o incidente, e `multi-fault` combina falha de nó, enlace e agente, expondo o limite do diagnóstico de falha única. Para executar a política adaptativa com um orçamento de seis sondagens por passo:

```powershell
python -m black_hole_networking --scenario node-outage --strategy adaptive --probe-budget 6 --seed 7
```

Para comparar sondagem periódica e adaptativa em 20 sementes pareadas e salvar as métricas:

```powershell
python -m black_hole_networking --scenario link-outage --benchmark-seeds 20 --seed 100 --output experiments/results/benchmark-link.json
```

Para executar uma varredura E13 reduzida de orçamento, perda e atraso:

```powershell
python -m black_hole_networking --observability-study --nodes 12 --steps 30 --study-seeds 2 --study-nodes 12 30 --study-budgets 2 4 6 --study-packet-losses 0 0.1 --study-core-link-losses 0 0.1 --study-delays 0 1 --study-topologies regional-chain regional-ring regional-mesh --study-couplings 0 0.5 1 --output experiments/results/e13-smoke.json
```

O E13 compara `periodic`, `adaptive` e `adaptive-dependency` com sementes pareadas, resultados brutos, diferenças e agregados. A variante dependency-aware evita sondar o mesmo nó duas vezes pelo mesmo domínio no mesmo passo. Além de orçamento, perda e atraso, `--study-nodes` varia o tamanho, `--study-topologies` compara famílias regionais, `--study-couplings` varia domínios de observadores e `--study-estimators` compara `bayes-independent` com `hmm-temporal`. O resumo inclui custo, cobertura, abstenção, frescor/atraso, entropia, Brier, log loss, ECE, permutação pareada com ajuste Holm e uma heurística de joelho de incerteza. Ao salvar, configuração, resultados brutos e relatório agregado vão para subpastas `configurations/`, `raw/` e `reports/`, com um manifesto no caminho indicado por `--output`. `--topology-family` aceita `regional-chain`, `regional-ring`, `regional-star` e `regional-mesh`; cada região ainda é uma estrela local. Os resultados são condicionados aos modelos simulados, não limites teóricos universais. `--probe-cost-budget` define o teto de custo de rota por passo. `--strict-invariants` ativa verificações estruturais durante uma execução.

Para fazer um red-team de calibração sob desvio de prior:

```powershell
python -m black_hole_networking --prior-shift-study --scenario node-outage --study-seeds 20 --assumed-priors 0.01 0.05 0.2 0.5 --output experiments/results/redteam-priors.json
```

O benchmark usa o mesmo número de sondagens por passo para as duas estratégias e compara sementes pareadas. Ele reporta intervalos normais aproximados de 95%, acerto top-1/top-3 do diagnóstico e posterior médio da hipótese injetada. Use várias dezenas de sementes para uma comparação mais informativa. Consulte as demais opções com:

```powershell
python -m black_hole_networking --help
```

Uma execução de referência com 20 sementes para falha no backbone está descrita em [`docs/RESULTADOS_BENCHMARK.md`](docs/RESULTADOS_BENCHMARK.md), com o JSON completo em [`experiments/benchmarks/link-outage-20-seeds.json`](experiments/benchmarks/link-outage-20-seeds.json). Nesse cenário, o diagnóstico top-1 ficou em 96,7% para sondagem periódica e 100% para adaptativa, enquanto a cobertura direta foi 45,8% e 29,6%, respectivamente. A adaptativa também teve menor custo de caminho. Isso mostra uma troca entre métricas; não demonstra que uma política é universalmente melhor.

## Replay visual 3D

Para gerar um experimento reproduzível, exportar um rastro visual e abri-lo no navegador:

```powershell
python -m black_hole_networking --scenario region-partition --seed 7 --strategy adaptive --probe-budget 6 --view-3d
```

O CLI salva o contrato visual em `experiments/results/visualizations/` com cenário, política, orçamento, seed e hash de configuração no nome. Com `--output arquivo.json`, também preserva o artefato científico completo e grava o replay ao lado com sufixo `.3d.json`. Para abrir uma execução já salva, use `--view-3d --trace caminho\experimento.json`; o comando aceita o artefato completo do simulador ou um contrato visual.

O servidor temporário atende somente em `127.0.0.1`, serve os arquivos estáticos do observatório e expõe apenas o rastro selecionado. Encerre com Ctrl+C no terminal. O visualizador usa Three.js 0.169.0 por CDN, então o navegador precisa de acesso à internet para baixar a biblioteca. A cena permite replay, seleção de passo, filtros independentes por zona HOC e conhecimento epistemológico, vista 2D, inspeção de evidências e diagnóstico. `ground_truth` fica oculto até ativar o modo de auditoria. As cores representam as zonas HOC, enquanto formas/texturas distinguem observado, inferido e desconhecido; cobertura, frescor, confiança e entropia permanecem como métricas separadas. O hash SHA-256 do contrato visual é incluído como `artifact_hash`.

O JSON de uma execução contém a configuração, grafo, caminhos, sondagens planejadas, observações entregues, heartbeats, verdade simulada usada apenas para avaliação, estimativas, diagnóstico por hipótese e uma linha temporal pronta para replay. A proveniência registra versão do modelo, commit Git quando disponível, seed, hashes canônicos da configuração e do resultado, e um resumo do ambiente. A mesma configuração e semente reproduzem o mesmo rastro sintético. Tempos de execução da máquina não fazem parte do modelo.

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

## Contrato do replay visual

O módulo `visualization_trace` projeta os artefatos científicos no schema visual `1.0.0`; a visualização não duplica a simulação nem executa inferência. Eventos mantêm `probe_step`, `observed_step` e `received_step`, e cada quadro guarda os indicadores HOC, estados epistemológicos, evidências, ranking de hipóteses e estado dos enlaces. Coordenadas são calculadas deterministicamente no navegador para organizar o grafo e não são distâncias físicas. A verdade simulada permanece em campo separado e só é mostrada em modo de auditoria.

## Histórico do protótipo

Os arquivos em [`legacy/`](legacy/) são o protótipo TCP local anterior e não fazem parte do simulador atual. Eles não fazem ARP scan nem monitoramento de rede real; o atraso baseado em `r_factor` é demonstrativo. Para executá-lo manualmente como demonstração, use `python -m legacy.singularity` e, em outro terminal, `python -m legacy.node`. O simulador atual fica isolado no pacote `black_hole_networking`.

## Uso responsável

O simulador usa dados sintéticos e não sonda a rede do computador. Uma futura integração real deverá ser opcional, limitada a ambientes autorizados e registrar o impacto de cada observação.

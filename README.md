# The Black Hole Networking

> Investigar até onde uma rede pode ser observada, o que pode ser inferido e quais informações continuam desconhecidas.

The Black Hole Networking é um projeto experimental sobre observabilidade parcial em sistemas distribuídos. Ele começa com cenários sintéticos para medir como perda, atraso e falhas afetam a reconstrução do estado de uma rede.

Os conceitos de buracos negros são **metáforas de organização**, não equivalências físicas. O núcleo representa processamento e inferência; o horizonte, a fronteira operacional de observabilidade; e a entropia, a incerteza sobre o estado estimado.

## Executar o experimento

Requisitos: Python 3.11 ou superior. O simulador usa somente a biblioteca padrão.

Na raiz do repositório, execute um cenário com falha de um dispositivo:

```powershell
python -m black_hole_networking --scenario node-outage --seed 7
```

Para salvar o rastro completo em JSON:

```powershell
python -m black_hole_networking --scenario region-partition --seed 7 --output experiments/results/region-partition.json
```

Outros cenários: `baseline`, `correlated-outage`. Os principais parâmetros podem ser alterados pela linha de comando; consulte:

```powershell
python -m black_hole_networking --help
```

O arquivo JSON contém a configuração, observações entregues, estado verdadeiro usado apenas para avaliação, estimativas, candidatos a eventos compartilhados e métricas do HOC. A mesma configuração e semente reproduzem o mesmo rastro sintético. Tempos de execução da máquina não fazem parte do modelo.

## O que o primeiro simulador representa

- Nós organizados em regiões e agentes de observação distribuídos, com domínios de falha distintos.
- Perda de sondagem, atraso de entrega e falhas intermitentes no enlace entre agentes e núcleo.
- Buffer local dos agentes quando não conseguem comunicar com o núcleo, com limite de capacidade.
- Falhas de um nó, partição regional de observação e indisponibilidade correlacionada de uma região.
- Separação entre disponibilidade real simulada, observações recebidas e estimativas do sistema.
- Classificações epistemológicas explícitas: `observed`, `inferred` e `unknown`.
- Um candidato a interrupção regional compartilhada. O evento indica correlação; não prova causa.

O simulador agrupa nós por região, mas ainda não modela enlaces individuais nem rotas no grafo. Não há descoberta de dispositivos em uma rede real, autenticação de agentes, banco de dados ou painel visual nesta etapa.

## Horizonte de Observabilidade Computacional (HOC)

O HOC é apresentado como um conjunto de indicadores, sem condensar cobertura, atualidade, confiança e incerteza em um único número:

- **Dentro (`inside`):** houve resposta direta no passo atual.
- **Fronteira (`frontier`):** há evidência recente, mas ela é inferida, contraditória ou antiga.
- **Fora (`outside`):** não há evidência utilizável na janela configurada. Isso não significa que o nó inexista ou esteja desligado.
- **Cobertura direta:** fração de nós registrados dentro do HOC.
- **Frescor:** atualidade média das últimas respostas diretas.
- **Confiança média:** confiança epistemológica das classificações, separada de frescor.
- **Incerteza normalizada:** entropia binária média da probabilidade estimada de indisponibilidade.

O estimador bayesiano é uma linha de base experimental. Ele usa uma probabilidade de perda configurada e as últimas observações de agentes distintos. Seus resultados dependem dessas hipóteses; não representam diagnóstico validado em redes reais.

## Testes

Execute os testes unitários incluídos:

```powershell
python -m unittest discover -s tests
```

Eles cobrem reprodutibilidade por semente, inferência conservadora diante de perdas independentes, interrupções regionais e o significado de ausência de evidência.

## Interface visual planejada

A próxima camada visual seguirá o conceito **Black Hole Observatory**: topologia 2D, fluxos sincronizados às observações, horizonte dimensionado por métricas reais e replay temporal de experimentos. Nós inferidos e desconhecidos terão tratamentos visuais distintos, com evidências e valores acessíveis sem depender apenas de cor ou animação. O 3D completo fica para depois da validação dessa visualização 2D.

## Histórico do protótipo

Os arquivos de raiz `singularity.py`, `node.py`, `gravity_core.py` e `event_horizon.py` são o protótipo TCP local anterior. Eles não fazem ARP scan nem monitoramento de rede real; o atraso baseado em `r_factor` é demonstrativo. O novo simulador fica isolado no pacote `black_hole_networking`.

## Uso responsável

O simulador usa dados sintéticos e não sonda a rede do computador. Uma futura integração real deverá ser opcional, limitada a ambientes autorizados e registrar o impacto de cada observação.

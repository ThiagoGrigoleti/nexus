# Comparação A/B · Órbita Curiosa

**Tema:** o projeto da NASA para testar um núcleo híbrido de motor aeronáutico. O roteiro curado usa o [artigo do projeto HyTEC](https://www.nasa.gov/general/first-portion-nasa-hybrid-jet-engine-project/). A fase de pesquisa registrou fonte, trecho e datas, e manteve o parecer editorial no mesmo run.

## Método

O motor renderizou as duas versões em sequência na mesma execução, com o mesmo roteiro, os mesmos WAVs verificados por SHA-256 e os mesmos tempos de legenda. A usa V2. B usa V3, com composição ajustada, um insert MagniX/NEAT e sinais sonoros procedurais nas entradas de cena. A primeira versão do insert expôs uma cartela inicial. A revisão visual ajustou o ponto de entrada para 43 s e moveu o rótulo de contexto para fora da área de footage. O insert é outro ensaio da NASA e é identificado como tal. [Acervo NASA Glenn / Jordan Cochran](https://images.nasa.gov/details/MagniX%20Time-lapse).

O render foi realizado com FFmpeg em CPU. RAM é o pico amostrado da árvore do processo a cada 250 ms, quando disponível. VRAM é o pico total observado no dispositivo, medido por `nvidia-smi`, incluindo outros processos. Os tempos são de render e não incluem pesquisa, download, inspeção e aprovação. Esta é uma observação de uma execução por versão.

| Medida | A · V2 | B · V3 |
| --- | ---: | ---: |
| Formato | 1080 × 1920, 30 fps, H.264/AAC | 1080 × 1920, 30 fps, H.264/AAC |
| Duração | 31,770 s | 31,770 s |
| Render | 18,469 s | 18,577 s |
| RAM amostrada | 347,1 MiB | 364,3 MiB |
| VRAM total amostrada | 1.310 MiB | 1.311 MiB |
| B-roll licenciado | 0 | 1 plano |
| Diferença média de luminância em dois pares de frames | 5,42 e 3,86 | 26,00 e 24,96 |
| Pico amostrado do áudio | −1,44 dBFS | −1,56 dBFS |
| RMS amostrado do áudio | −17,05 dBFS | −17,07 dBFS |
| Falhas de render da execução | 0 | 0 |
| Custo em serviços externos da produção | US$ 0 | US$ 0 |

## Leitura editorial

A preserva a sequência explícita de três etapas no diagrama. B mostra equipamento real na explicação e aumenta a variação visual entre as cenas. A relevância do insert é o ambiente de teste, não a demonstração do resultado técnico narrado. A locução tem a mesma prosódia nas duas versões porque usa o mesmo áudio de origem. A mixagem da versão B acrescenta sinais discretos sem clipping detectado na análise de PCM. A duração igual isola a mudança de ritmo visual das mudanças de texto ou velocidade de fala.

As duas versões passaram pelos indicadores automáticos. A versão B recebeu o parecer formal do gate. A legibilidade do rótulo foi conferida visualmente e a versão revista foi aprovada no dashboard para publicação simulada. A luminância descreve a amostra de frames da execução.

- [MP4 A](../data/phase3-final/artifacts/media_factory/27bd1fed9c164ce4859672ecd2ab9e05/8e3c3fee9885469fb39c7b5a5f16750b/baseline-v2.mp4)
- [MP4 B](../data/phase3-final/artifacts/media_factory/27bd1fed9c164ce4859672ecd2ab9e05/8e3c3fee9885469fb39c7b5a5f16750b/creative-v3.mp4)
- [Contact sheet](../data/phase3-final/artifacts/media_factory/27bd1fed9c164ce4859672ecd2ab9e05/f88c724b845f4a6585fea5db8740f2a6/contact-sheet.jpg)
- [JSON de métricas](../data/phase3-final/artifacts/media_factory/27bd1fed9c164ce4859672ecd2ab9e05/f88c724b845f4a6585fea5db8740f2a6/comparison.json)


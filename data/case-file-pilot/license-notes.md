# Proveniência e licença · uso interno

O ZIP `case-file-story.skill` foi extraído em `source/` e inspecionado como material externo. O arquivo não contém licença do código nem a pasta `sfxkit` ou o `LICENSE-SOUNDS` citados no guia. A menção a CC0 no guia cobre o pacote de sons referido, cuja distribuição e cadeia de direitos não puderam ser verificadas no ZIP. Nenhuma autorização comercial do pacote foi constatada.

O launcher original e a demo D.B. Cooper não foram executados. O piloto usa implementação isolada, cenas originais, formas geradas em código, sons procedurais e fontes já instaladas no Windows (sem redistribuir os arquivos de fonte). O Piper `en_US-kathleen-medium` e o Faster Whisper Tiny vieram do ambiente NEXUS. O model card local do Piper declara CC0 para o dataset. O piloto permanece interno. Não foi feita liberação comercial dos componentes ou da voz.

| Componente | Referência no ZIP | Prova Windows |
|---|---|---|
| Sprites e halftone | `props.py`, `collage.py` | Laptop original com recorte, sombra e trama de pontos |
| Papel | `wall.py` | Grão procedural com semente fixa |
| Câmera | `lib2.py` | Aproximação suave e deslocamento |
| Tipografia e marcador | `lib2.py` | Entrada animada e faixa amarela |
| Transições | `lib2.py` | Cortina vertical delimitada por marcador |
| Painel de evidências | `collage.py` | Cartões tipográficos das etapas, sem evidência documental inventada |
| Sound design | `audio.py` | Ruído filtrado, impactos e varredura alinhados às ações |

A adaptação em `prototype/render.py` fixa 1080 × 1920 e deriva o tamanho enviado ao FFmpeg dessas dimensões. As coordenadas foram recompostas para retrato. O pacote original continua preservado em `source/`. A execução direta do renderer externo ficou sem homologação neste ambiente, que não tinha Cairo/OpenCV. O protótipo usa Pillow e NumPy já instalados. Nenhum comando de instalação da skill foi executado.

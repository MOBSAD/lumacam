# LumaCam

Aplicativo de webcam enxuto para Arch Linux, Wayland e Hyprland. Lê câmeras V4L2 com baixa latência e oferece fotos, gravação H.264 e controles básicos de imagem.

## Recursos

- Preview responsivo com captura em thread dedicada e buffer de um frame.
- Foto JPEG e vídeo MP4/H.264 em `~/Imagens/Webcam`.
- Espelho, congelamento de imagem e indicador discreto de gravação.
- Controles V4L2 para brilho e contraste quando expostos pela câmera.
- SDL2 em Wayland, sem Electron ou Qt.

## Arquitetura

O projeto separa as responsabilidades para preservar a fluidez da janela:

| Módulo | Responsabilidade |
| --- | --- |
| `capture.py` | Abre V4L2 e mantém o frame mais recente em uma thread dedicada. |
| `app.py` | Renderiza a interface SDL2/Wayland e processa atalhos. |
| `recording.py` | Envia frames a uma thread de gravação com `ffmpeg`/H.264. |
| `v4l2.py` | Ajusta controles expostos por `v4l2-ctl`. |
| `__main__.py` | Configura Wayland e argumentos de linha de comando. |

## Pré-requisitos (Arch Linux)

```bash
sudo pacman -Syu python uv v4l-utils ffmpeg sdl2
```

Seu usuário precisa ter permissão de leitura e escrita em `/dev/video0`. Se necessário, adicione-o ao grupo `video` e entre na sessão novamente:

```bash
sudo usermod -aG video $USER
```

## Executar

```bash
uv run lumacam
```

Para selecionar outra câmera ou resolução:

```bash
uv run lumacam --device /dev/video2 --width 640 --height 480 --fps 30
```

## Atalhos

| Tecla | Ação |
| --- | --- |
| `S` | Salva uma foto JPEG |
| `R` | Inicia ou encerra a gravação |
| `M` | Alterna o espelho horizontal |
| `F` | Congela ou retoma o preview |
| `Ctrl` + `↑` / `↓` | Aumenta / reduz brilho |
| `Ctrl` + `→` / `←` | Aumenta / reduz contraste |
| `Q` ou `Esc` | Encerra e libera a webcam |

## Status e roadmap

Cada etapa é pequena, verificável e pode gerar seu próprio commit/PR.

### Etapa 1 — MVP funcional

- [x] Projeto Python gerenciado por `uv`.
- [x] Captura V4L2 com thread dedicada e preview Wayland.
- [x] Foto JPEG, espelho, congelamento e saída segura.
- [x] Gravação MP4/H.264 assíncrona.
- [x] Interface escura responsiva e atalhos visíveis.

### Etapa 2 — Configuração da câmera

- [ ] Painel de dispositivos e escolha de `/dev/video*`.
- [ ] Resolução e FPS detectados automaticamente via V4L2.
- [ ] Controles de foco e exposição, quando suportados.
- [ ] Persistência das preferências em arquivo local.

### Etapa 3 — Experiência de uso

- [ ] Botões clicáveis para as ações já disponíveis por atalho.
- [ ] Seletor de pasta de saída e atalho para abrir a última captura.
- [ ] Temporizador, contagem regressiva e burst de fotos.
- [ ] Medidor discreto de FPS e resolução efetiva.

### Etapa 4 — Robustez e distribuição

- [ ] Testes unitários para V4L2, nomes de arquivos e gravação.
- [ ] Tratamento visual para câmera desconectada/reconectada.
- [ ] Lint, formatação e CI no GitHub Actions.
- [ ] Empacotamento para instalação local no Arch Linux.

## Próxima implementação sugerida

A próxima parte recomendada é a **Etapa 2: descoberta e seleção de câmera**. Ela elimina a dependência fixa de `/dev/video0` e prepara o terreno para resolução, FPS e controles mais completos.

## Desenvolvimento

As dependências e o ambiente virtual são gerenciados pelo `uv`:

```bash
uv sync
uv run lumacam --help
```

O projeto ainda não inclui testes de integração porque eles exigem uma câmera V4L2 real e uma sessão gráfica Wayland.

Ao adicionar uma funcionalidade, atualize nesta página: recursos, atalhos/argumentos afetados e o item correspondente do roadmap. Isso mantém o repositório útil tanto para uso pessoal quanto para colaboradores.

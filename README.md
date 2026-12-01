# LumaCam

Aplicativo de webcam enxuto para Arch Linux, Wayland e Hyprland. Lê câmeras V4L2 com baixa latência e oferece fotos, gravação H.264 e controles básicos de imagem.

## Recursos

- Preview responsivo com captura em thread dedicada e buffer de um frame.
- Foto JPEG e vídeo MP4/H.264 em `~/Imagens/Webcam`.
- Espelho, congelamento de imagem e indicador discreto de gravação.
- Controles V4L2 para brilho e contraste quando expostos pela câmera.
- SDL2 em Wayland, sem Electron ou Qt.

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

## Desenvolvimento

As dependências e o ambiente virtual são gerenciados pelo `uv`:

```bash
uv sync
uv run lumacam --help
```

O projeto ainda não inclui testes de integração porque eles exigem uma câmera V4L2 real e uma sessão gráfica Wayland.

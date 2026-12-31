# The cm-luanti image: the Luanti server with the CherryMountain game
# (luanti/README.md). The game is self-contained (its own blocks, textures and
# player model), so the image needs no download at build or run time and works
# in the air gap. Published as ghcr.io/ghostofgoes/brew/cm-luanti by the
# Luanti workflow (.github/workflows/luanti.yml).
#
#   docker build -t cm-luanti luanti
#   docker run --rm --network host -e CM_PASSWORD=... -v cm-luanti:/data cm-luanti
#
# The base is linuxserver.io's Luanti server (Alpine), pinned by digest; its
# s6 init is not used, the entry point runs the server directly.
FROM docker.io/linuxserver/luanti:5.18.0-ls53@sha256:08be6d41ae0a2e86e4127d4a40d27d824d9ef6e17fc2f9d62cf9245296175ffd

LABEL org.opencontainers.image.title="cm-luanti" \
      org.opencontainers.image.description="The CherryMountain Brewery range as a Luanti world, live from cm-viz, with the white cell's console" \
      org.opencontainers.image.source="https://github.com/GhostofGoes/brew" \
      org.opencontainers.image.url="https://github.com/GhostofGoes/brew/pkgs/container/brew%2Fcm-luanti" \
      org.opencontainers.image.documentation="https://github.com/GhostofGoes/brew/blob/main/luanti/README.md" \
      org.opencontainers.image.authors="GhostofGoes" \
      org.opencontainers.image.vendor="GhostofGoes" \
      org.opencontainers.image.licenses="AGPL-3.0-only AND GPL-3.0-only AND LGPL-2.1-or-later"

COPY game/cherrymountain /usr/share/luanti/games/cherrymountain
COPY container/licenses /usr/share/doc/cm-luanti
COPY --chmod=0755 container/entrypoint.sh /usr/local/bin/cm-luanti

ENV CM_DATA=/data
VOLUME ["/data"]
EXPOSE 30000/udp
ENTRYPOINT ["/usr/local/bin/cm-luanti"]

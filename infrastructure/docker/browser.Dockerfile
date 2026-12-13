FROM mcr.microsoft.com/playwright:v1.49.0-jammy

RUN useradd -m -u 10001 sentinel
USER 10001
WORKDIR /home/sentinel

ENTRYPOINT ["/usr/bin/tini", "--", "node", "/opt/browser/server.js"]

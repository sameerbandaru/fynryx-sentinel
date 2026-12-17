FROM mcr.microsoft.com/playwright:v1.49.0-jammy

RUN useradd -m -u 10001 sentinel \
    && mkdir -p /opt/browser \
    && chown -R sentinel:sentinel /opt/browser

COPY --chown=sentinel:sentinel services/agent/browser/server.js /opt/browser/server.js

USER 10001
WORKDIR /home/sentinel

ENTRYPOINT ["node", "/opt/browser/server.js"]

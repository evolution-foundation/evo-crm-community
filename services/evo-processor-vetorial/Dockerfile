# Imagem do processor dos agentes nativos com a correção das ferramentas HTTP.
# Camada fina sobre a imagem oficial: só substitui custom_tools.py.
# Base: digest em produção em 09/12/2026 (o arquivo original é idêntico ao do submódulo 5769ec6).
ARG BASE=evoapicloud/evo-ai-processor-community@sha256:75b090e811b23afac0846dbd739824272f1543a9d3cc756af9e411adcf846e48
FROM ${BASE}
ARG VCS_REF=dev
LABEL org.opencontainers.image.revision=${VCS_REF} \
      org.opencontainers.image.description="evo-ai-processor + ferramentas HTTP com parametros reais (Vetorial)"
COPY custom_tools.py /app/src/services/adk/custom_tools.py

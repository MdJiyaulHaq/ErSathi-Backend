# Unprivileged nginx — runs as the nginx user, listens on 8080.
FROM nginxinc/nginx-unprivileged:1-alpine
LABEL maintainer="mdjiyaulhaq"

# Static config (no runtime templating needed) — dropped straight into conf.d
COPY ./default.conf /etc/nginx/conf.d/default.conf

# Static/media files arrive via compose volumes at /app/staticfiles and /app/media.
EXPOSE 8080

FROM node:26-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Baked into the bundle at build time (Vite only exposes VITE_* vars).
ARG VITE_CONTEXT_WINDOW=1048576
ENV VITE_CONTEXT_WINDOW=$VITE_CONTEXT_WINDOW
RUN npm run build

# Unprivileged nginx (runs as uid 101, listens on 8080) so no root process serves traffic.
FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"]

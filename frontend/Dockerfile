# Frontend image: build Node mein, serve nginx se (final image mein Node nahi).
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
# Lock file ho to npm ci (bilkul wahi versions), warna npm install.
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080

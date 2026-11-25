# Build stage
FROM node:20-slim AS build
WORKDIR /app
COPY package*.json ./
RUN npm install --legacy-peer-deps
COPY . .
ARG VITE_EMPRESA_NOMBRE
ARG VITE_EMPRESA_DOMINIO
ENV VITE_EMPRESA_NOMBRE=$VITE_EMPRESA_NOMBRE VITE_EMPRESA_DOMINIO=$VITE_EMPRESA_DOMINIO
RUN npm run build

# Production stage
FROM nginx:stable-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]

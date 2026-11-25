FROM postgres:15-alpine
RUN apk add --no-cache openssl tzdata
COPY respaldar.sh restaurar.sh ciclo.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/respaldar.sh /usr/local/bin/restaurar.sh /usr/local/bin/ciclo.sh
ENTRYPOINT ["/usr/local/bin/ciclo.sh"]

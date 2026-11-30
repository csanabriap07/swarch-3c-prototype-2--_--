FROM alpine:3.20

# Small one-shot image: generates a local CA and the server certificate used by
# Kanasta Web and the API Gateway (Lab 4: Secure Channel).
RUN apk add --no-cache openssl
COPY generate.sh /generate.sh
ENTRYPOINT ["sh", "/generate.sh"]

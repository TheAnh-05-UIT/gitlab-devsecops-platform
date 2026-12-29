FROM alpine:3.25.1
RUN adduser -D -u 10001 app
USER 10001
CMD ["sh", "-c", "echo image-from-internal-registry; id -u"]

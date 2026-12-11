# Sauvegardes : même version de PostgreSQL que la base (pg_dump / pg_restore), chiffrement OpenSSL.
FROM postgres:18
RUN apt-get update && apt-get install -y --no-install-recommends openssl && rm -rf /var/lib/apt/lists/*
COPY backup.sh restore-test.sh run.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/backup.sh /usr/local/bin/restore-test.sh /usr/local/bin/run.sh
ENTRYPOINT ["/usr/local/bin/run.sh"]

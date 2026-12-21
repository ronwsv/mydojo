set -u
# Isola a fila: mesmo Redis, mas banco 15 (a produção usa o 0) — este worker de teste nunca vê tarefas reais.
export REDIS_URL=$(echo "$REDIS_URL" | sed 's#/[0-9]*$#/15#')
echo "broker de teste: $(echo "$REDIS_URL" | sed -E 's#://[^@]*@#://***@#')"
celery -A app.worker.celery_app worker --loglevel=warning --concurrency=1 > /tmp/w.log 2>&1 &
WPID=$!
OK=0
for i in $(seq 1 12); do
  sleep 2
  if timeout 8 celery -A app.worker.celery_app inspect ping --timeout 3 2>/dev/null | grep -q pong; then OK=1; echo "FILA: worker respondeu ao ping (~$((i*2))s)"; break; fi
done
kill $WPID 2>/dev/null; wait $WPID 2>/dev/null
[ "$OK" = 1 ] || { echo "FILA: SEM RESPOSTA — não prossiga"; tail -15 /tmp/w.log; exit 1; }

# Locust load test scripts

默认脚本会把当前项目链路压成三类用户：
- Search + Quote
- Search + Quote + Hold + Order + Payment
- Search + Quote + Hold + Order + Payment + Journey smoke

常见用法：

```bash
docker compose up -d backend db redis celery_worker celery_beat prometheus grafana
make seed-demo-with-pricing
make loadtest-ui
```

然后打开：
- Locust: http://localhost:8089
- Grafana: http://localhost:3000
- Prometheus: http://localhost:9090

无 UI 的一次性压测：

```bash
docker compose run --rm locust \
  --headless \
  -u 40 \
  -r 5 \
  --run-time 3m \
  --stop-timeout 30
```

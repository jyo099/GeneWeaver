"use strict";

(() => {
    const element = (id) => document.getElementById(id);

    const prefix = document.querySelector(
        'meta[name="api-prefix"]'
    ).content.replace(/\/$/, "");

    const history = [];
    const maxSamples = 60;
    const refreshInterval = 5000;

    let timer = null;
    let loading = false;
    let stopped = false;
    let lastSample = null;

    function text(id, value) {
        element(id).textContent = value ?? "--";
    }

    function percent(value) {
        return Number.isFinite(value)
            ? `${value.toFixed(1)}%`
            : "--";
    }

    function gibibytes(value) {
        return Number.isFinite(value)
            ? `${(value / 1073741824).toFixed(2)} GiB`
            : "--";
    }

    function progress(id, value) {
        const bar = element(id);

        if (Number.isFinite(value)) {
            bar.value = value;
        } else {
            bar.removeAttribute("value");
        }
    }

    function renderService(id, service) {
        const node = element(id);
        const available = service?.status === "available";

        node.textContent = available
            ? `Available (${service.latency_ms ?? "--"} ms)`
            : "Unavailable";

        node.classList.toggle(
            "monitor-available",
            available
        );

        node.classList.toggle(
            "monitor-unavailable",
            !available
        );
    }

    function drawHistory() {
        const canvas = element("monitor-history");
        const ctx = canvas.getContext("2d");

        const width = canvas.width;
        const height = canvas.height;

        const left = 55;
        const right = width - 20;
        const top = 20;
        const bottom = height - 30;

        ctx.clearRect(0, 0, width, height);

        ctx.font = "13px Segoe UI";
        ctx.fillStyle = "#9baec6";
        ctx.strokeStyle = "#26364d";
        ctx.lineWidth = 1;

        for (let value = 0; value <= 100; value += 25) {
            const y = bottom -
                (value / 100) * (bottom - top);

            ctx.beginPath();
            ctx.moveTo(left, y);
            ctx.lineTo(right, y);
            ctx.stroke();

            ctx.fillText(`${value}%`, 5, y + 4);
        }

        if (history.length < 2) {
            ctx.fillText(
                "Collecting live measurements...",
                left + 20,
                height / 2
            );

            return;
        }

        function drawSeries(key, color) {
            ctx.strokeStyle = color;
            ctx.lineWidth = 2.5;

            ctx.beginPath();

            let connected = false;

            history.forEach((sample, index) => {
                const value = sample[key];

                if (!Number.isFinite(value)) {
                    connected = false;
                    return;
                }

                const x = left +
                    (index / (history.length - 1)) *
                    (right - left);

                const y = bottom -
                    (value / 100) * (bottom - top);

                if (connected) {
                    ctx.lineTo(x, y);
                } else {
                    ctx.moveTo(x, y);
                    connected = true;
                }
            });

            ctx.stroke();
        }

        drawSeries("cpu", "#2dd4bf");
        drawSeries("memory", "#60a5fa");
    }

    function render(data) {
        const cpu = data.cpu.utilization_percent;
        const memory = data.memory.utilization_percent;

        text("monitor-cpu", percent(cpu));
        text("monitor-memory", percent(memory));

        progress("monitor-cpu-bar", cpu);
        progress("monitor-memory-bar", memory);

        text(
            "monitor-cores",
            `${data.cpu.physical_cores ?? "--"} cores / ` +
            `${data.cpu.logical_cores ?? "--"} threads`
        );

        text(
            "monitor-memory-detail",
            `${gibibytes(data.memory.used_bytes)} / ` +
            gibibytes(data.memory.total_bytes)
        );

        const gpu = data.gpu.devices?.[0];

        text(
            "monitor-gpu",
            gpu ? percent(gpu.utilization_percent) : "N/A"
        );

        text(
            "monitor-gpu-name",
            gpu
                ? gpu.name
                : data.gpu.reason || "Telemetry unavailable"
        );

        text(
            "monitor-backend",
            data.configured_backend.toUpperCase()
        );

        renderService(
            "monitor-database",
            data.services.database
        );

        renderService(
            "monitor-redis",
            data.services.redis
        );

        const hours = Math.floor(
            data.host_uptime_seconds / 3600
        );

        const minutes = Math.floor(
            (data.host_uptime_seconds % 3600) / 60
        );

        text("monitor-uptime", `${hours}h ${minutes}m`);

        text(
            "monitor-updated",
            `Last measured: ${
                new Date(data.collected_at).toLocaleString()
            }`
        );

        if (lastSample !== data.collected_at) {
            history.push({ cpu, memory });
            lastSample = data.collected_at;

            if (history.length > maxSamples) {
                history.shift();
            }
        }

        drawHistory();

        text("monitor-status", "Telemetry connected");
    }

    function clearMeasurements() {
        [
            "monitor-cpu",
            "monitor-memory",
            "monitor-cores",
            "monitor-memory-detail",
            "monitor-gpu",
            "monitor-gpu-name",
            "monitor-backend",
            "monitor-uptime"
        ].forEach((id) => text(id, "--"));

        progress("monitor-cpu-bar", null);
        progress("monitor-memory-bar", null);

        ["monitor-database", "monitor-redis"].forEach(
            (id) => {
                const node = element(id);

                node.textContent = "Unknown";

                node.classList.remove(
                    "monitor-available",
                    "monitor-unavailable"
                );
            }
        );

        history.push({ cpu: null, memory: null });

        if (history.length > maxSamples) {
            history.shift();
        }

        drawHistory();
    }

    async function refresh() {
        if (loading || stopped || document.hidden) {
            return;
        }

        loading = true;

        clearTimeout(timer);

        const button = element("monitor-refresh");

        button.disabled = true;

        const controller = new AbortController();

        const timeout = setTimeout(
            () => controller.abort(),
            10000
        );

        try {
            const response = await fetch(
                `${prefix}/telemetry`,
                {
                    signal: controller.signal,
                    cache: "no-store",
                    headers: {
                        Accept: "application/json"
                    }
                }
            );

            if (response.status === 403) {
                stopped = true;
                throw new Error("Telemetry access restricted");
            }

            if (!response.ok) {
                throw new Error("Telemetry request failed");
            }

            const data = await response.json();

            render(data);

        } catch (error) {
            clearMeasurements();

            text(
                "monitor-status",
                stopped
                    ? "Telemetry access restricted"
                    : "Telemetry unavailable"
            );

            text(
                "monitor-updated",
                "Current measurements could not be retrieved."
            );

        } finally {
            clearTimeout(timeout);

            loading = false;
            button.disabled = stopped;

            if (!stopped && !document.hidden) {
                timer = setTimeout(
                    refresh,
                    refreshInterval
                );
            }
        }
    }

    element("monitor-refresh").addEventListener(
        "click",
        refresh
    );

    document.addEventListener(
        "visibilitychange",
        () => {
            clearTimeout(timer);

            if (!document.hidden) {
                refresh();
            }
        }
    );

    window.addEventListener("pagehide", () => {
        clearTimeout(timer);
    });

    window.addEventListener("pageshow", () => {
        refresh();
    });

    drawHistory();
    refresh();
})();
(function attachDynamicIsoColor() {
    var mapObj = window.__MAP__;
    var isoLayer = window.__ISO_LAYER__;
    if (!mapObj || !isoLayer) {
        setTimeout(attachDynamicIsoColor, 50);
        return;
    }

    var baseOrigin = L.latLng(__ORIGIN_LAT__, __ORIGIN_LON__);
    var WALK_METERS_PER_MIN = __WALK_M_PER_MIN__;  // config.WALK_SPEED_M_MIN

    function colorByBand(label) {
        if (label === '0-10') return '#1a9850';
        if (label === '10-20') return '#66bd63';
        if (label === '20-30') return '#a6d96a';
        if (label === '30-40') return '#fee08b';
        if (label === '40-50') return '#f46d43';
        return '#d73027';
    }

    function hatchStrokeColor(label) {
        var hex = String(colorByBand(label)).replace('#', '');
        var r = parseInt(hex.slice(0, 2), 16);
        var g = parseInt(hex.slice(2, 4), 16);
        var b = parseInt(hex.slice(4, 6), 16);
        return 'rgb(' + Math.max(0, Math.round(r * 0.35)) + ',' + Math.max(0, Math.round(g * 0.35)) + ',' + Math.max(0, Math.round(b * 0.35)) + ')';
    }

    var patternsReady = false;

    function ensurePatternDefs() {
        if (patternsReady) return true;

        var svg = null;
        isoLayer.eachLayer(function(layer) {
            if (!svg && layer && layer._path && layer._path.ownerSVGElement) {
                svg = layer._path.ownerSVGElement;
            }
        });
        if (!svg) return false;

        var defs = svg.querySelector('defs[data-iso-patterns="1"]');
        if (!defs) {
            defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
            defs.setAttribute('data-iso-patterns', '1');
            svg.insertBefore(defs, svg.firstChild);
        }

        var labels = ['0-10', '10-20', '20-30', '30-40', '40-50', '50-60'];
        labels.forEach(function(label) {
            var pid = 'iso_walk_hatch_' + label.replace('-', '_');
            if (defs.querySelector('#' + pid)) return;

            var pattern = document.createElementNS('http://www.w3.org/2000/svg', 'pattern');
            pattern.setAttribute('id', pid);
            pattern.setAttribute('patternUnits', 'userSpaceOnUse');
            pattern.setAttribute('width', '8');
            pattern.setAttribute('height', '8');
            pattern.setAttribute('patternTransform', 'rotate(45)');

            var bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
            bg.setAttribute('x', '0');
            bg.setAttribute('y', '0');
            bg.setAttribute('width', '8');
            bg.setAttribute('height', '8');
            bg.setAttribute('fill', colorByBand(label));
            pattern.appendChild(bg);

            var stripe = document.createElementNS('http://www.w3.org/2000/svg', 'line');
            stripe.setAttribute('x1', '0');
            stripe.setAttribute('y1', '0');
            stripe.setAttribute('x2', '0');
            stripe.setAttribute('y2', '8');
            stripe.setAttribute('stroke', hatchStrokeColor(label));
            stripe.setAttribute('stroke-opacity', '0.9');
            stripe.setAttribute('stroke-width', '2');
            pattern.appendChild(stripe);

            defs.appendChild(pattern);
        });

        patternsReady = true;
        return true;
    }

    function applyFillPattern(layer, label, modeLabel, latlng) {
        if (!layer) return;

        var fillValue = colorByBand(label);

        if (layer.setStyle) {
            layer.setStyle({
                fillColor: fillValue,
                fillOpacity: 0.55
            });
        }

        if (layer._path) {
            layer._path.style.fill = fillValue;
            layer._path.setAttribute('fill', fillValue);
        }
    }

    function styleByMode(modeLabel) {
        return { color: '#ffffff', weight: 1.3, dashArray: null, fillOpacity: 0.55 };
    }

    function bandFromReach(mins) {
        if (mins <= 10) return '0-10';
        if (mins <= 20) return '10-20';
        if (mins <= 30) return '20-30';
        if (mins <= 40) return '30-40';
        if (mins <= 50) return '40-50';
        return '50-60';
    }

    function updateLegendAreaMap(areaByBand) {
        var keys = ['0-10', '10-20', '20-30', '30-40', '40-50', '50-60'];
        keys.forEach(function(k) {
            var id = 'legend-area-' + k.replace('-', '_');
            var el = document.getElementById(id);
            if (el) el.textContent = (areaByBand[k] || 0).toFixed(3) + ' km²';
        });
        var total = (areaByBand['0-10'] || 0) + (areaByBand['10-20'] || 0);
        var totalEl = document.getElementById('legend-area-total-20');
        if (totalEl) totalEl.textContent = total.toFixed(3) + ' km²';
    }

    function updateLegendModeCounts(modeCounts) {
        var ptEl = document.getElementById('legend-count-pt');
        if (ptEl) ptEl.textContent = String(modeCounts['transporte público'] || 0);

        var walkEl = document.getElementById('legend-count-walk');
        if (walkEl) walkEl.textContent = String(modeCounts['a pé'] || 0);
    }

    function refreshIsochrones(latlng) {
        var areaByBand = {'0-10': 0, '10-20': 0, '20-30': 0, '30-40': 0, '40-50': 0, '50-60': 0};
        var modeCounts = {'transporte público': 0, 'a pé': 0};
        isoLayer.eachLayer(function(layer) {
            if (!layer || !layer.feature || !layer.feature.properties) return;
            var props = layer.feature.properties;
            var cLat = Number(props.center_lat);
            var cLon = Number(props.center_lon);
            var baseReach = Number(props.reach_min);
            if (!isFinite(cLat) || !isFinite(cLon) || !isFinite(baseReach)) return;

            var cPoint = L.latLng(cLat, cLon);
            var dNow = mapObj.distance(latlng, cPoint);
            var dBase = mapObj.distance(baseOrigin, cPoint);
            var estMin = baseReach + ((dNow - dBase) / WALK_METERS_PER_MIN);
            var walkMin = dNow / WALK_METERS_PER_MIN;
            var bandLabel = bandFromReach(estMin);
            var mode = walkMin <= estMin ? 'a pé' : 'transporte público';

            props.band_label = bandLabel;
            props.band_mode = mode;

            var styleMode = styleByMode(mode);
            if (layer.setStyle) {
                layer.setStyle({
                    fillColor: colorByBand(bandLabel),
                    color: styleMode.color,
                    weight: styleMode.weight,
                    dashArray: styleMode.dashArray,
                    fillOpacity: styleMode.fillOpacity
                });
            }
            applyFillPattern(layer, bandLabel, mode, latlng);

            var areaKm2 = Number(props.area_km2 || 0);
            if (isFinite(areaKm2)) {
                areaByBand[bandLabel] = (areaByBand[bandLabel] || 0) + areaKm2;
            }

            modeCounts[mode] = (modeCounts[mode] || 0) + 1;
        });
        updateLegendAreaMap(areaByBand);
        updateLegendModeCounts(modeCounts);
    }

    var latestLatLng = null;
    var rafScheduled = false;
    var lastComputedLatLng = null;
    var lastRunAt = 0;
    var lastDurationMs = 16;

    function currentMinMoveMeters() {
        var b = mapObj.getBounds();
        var diagonal = mapObj.distance(b.getSouthWest(), b.getNorthEast());
        var scaled = diagonal / 220.0;
        return Math.max(6, Math.min(120, scaled));
    }

    function currentMinIntervalMs() {
        return Math.max(16, Math.min(220, lastDurationMs * 1.5));
    }

    function shouldRecompute(latlng, force) {
        if (force) return true;
        if (!lastComputedLatLng) return true;
        return mapObj.distance(latlng, lastComputedLatLng) >= currentMinMoveMeters();
    }

    function scheduleRefresh(latlng, force) {
        latestLatLng = latlng;
        if (rafScheduled) return;

        rafScheduled = true;
        window.requestAnimationFrame(function() {
            rafScheduled = false;
            if (!latestLatLng) return;

            var now = performance.now();
            if (!force && now - lastRunAt < currentMinIntervalMs()) return;
            if (!shouldRecompute(latestLatLng, force)) return;

            var t0 = performance.now();
            refreshIsochrones(latestLatLng);
            var t1 = performance.now();

            lastDurationMs = Math.max(8, t1 - t0);
            lastRunAt = now;
            lastComputedLatLng = latestLatLng;
        });
    }

    function bindMove() {
        ensurePatternDefs();
        mapObj.on('mousemove', function(e) {
            scheduleRefresh(e.latlng, false);
        });
        mapObj.on('click', function(e) {
            scheduleRefresh(e.latlng, true);
        });
        scheduleRefresh(baseOrigin, true);
    }

    // Segunda fonte de posição, além do mousemove nativo acima: o dashboard FeedNPlay
    // (feednplay_dashboard.html) reencaminha por postMessage a presença detetada pela
    // câmara de topo (ver src/feednplay/bridge.py) - evaluate_js do bridge só chega ao
    // documento de topo, nunca diretamente a este iframe, daí o postMessage em vez de um
    // CustomEvent local. x/y vêm normalizados 0-1 (esquerda/direita, perto/longe) dentro da
    // zona de interação da câmara - por agora mapeados 1:1 para a área do próprio mapa,
    // tal como um mousemove sintético. Sem presença nenhuma (`active: false`), volta à
    // origem por omissão em vez de ficar preso na última posição. Isto NÃO substitui
    // bindMove() - as duas fontes coexistem, por isso este ficheiro continua a funcionar
    // sozinho num browser normal (sem o bridge) tal como antes.
    function bindFnpPosition() {
        window.addEventListener('message', function(event) {
            var payload = event.data && event.data.__fnpPosition;
            if (!payload) return;

            if (!payload.active) {
                scheduleRefresh(baseOrigin, true);
                return;
            }

            var rect = mapObj.getContainer().getBoundingClientRect();
            var point = L.point(payload.x * rect.width, payload.y * rect.height);
            var latlng = mapObj.containerPointToLatLng(point);
            scheduleRefresh(latlng, false);
        });
    }

    bindMove();
    bindFnpPosition();
})();

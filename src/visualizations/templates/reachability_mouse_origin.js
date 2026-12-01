(function attachMouseOrigin() {
    var mapObj = window.__MAP__;
    if (!mapObj) {
        setTimeout(attachMouseOrigin, 50);
        return;
    }

    mapObj.getContainer().style.cursor = 'crosshair';

    var originHalo = L.circleMarker([__ORIGIN_LAT__, __ORIGIN_LON__], {
        radius: 14,
        color: '#111111',
        fillColor: '#ffffff',
        fillOpacity: 0.18,
        opacity: 0.85,
        weight: 1.2,
        interactive: false
    }).addTo(mapObj);

    var originPoint = L.circleMarker([__ORIGIN_LAT__, __ORIGIN_LON__], {
        radius: 7,
        color: '#b30000',
        fillColor: '#e34a33',
        fillOpacity: 1.0,
        weight: 2
    }).addTo(mapObj);

    originPoint.bindTooltip('Origem dinâmica (__DAY__ __TIME__)', {sticky: true, permanent: false});

    mapObj.on('mousemove', function(e) {
        originHalo.setLatLng(e.latlng);
        originPoint.setLatLng(e.latlng);
        originHalo.bringToFront();
        originPoint.bringToFront();
        originPoint.setTooltipContent(
            'Origem dinâmica (__DAY__ __TIME__)' +
            '<br>Lat: ' + e.latlng.lat.toFixed(5) +
            ' | Lon: ' + e.latlng.lng.toFixed(5)
        );
    });
})();

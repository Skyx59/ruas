import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import MapView, { Circle, Marker, Polyline } from 'react-native-maps';
import { isCoordinate } from '../utils/validation';
import { theme } from '../theme';
import V3Icon from './V3Icon';
import { AppText } from './ui';

const markerAssets = {
  flood: ['markerFlood', 'markerSign'],
  traffic: ['markerTraffic', 'markerSign'],
  obstacle: ['markerObstacle', 'markerObstacleSign'],
};
const DEFAULT_CENTER = { latitude: -6.9147, longitude: 107.6098 };
const DEFAULT_DELTA = 0.04;
// Zoom paling dekat saat menyesuaikan peta ke titik-titik (sekitar 1,3 km). Kamera mengikuti jumlah dan
// sebaran titik: beberapa titik berdekatan diperbesar, titik yang tersebar jauh membuat peta mengecil.
const MIN_FIT_DELTA = 0.012;
const FIT_MARGIN = 1.6;

function IncidentMarker({ type }) {
  const [asset, sign] = markerAssets[type] || markerAssets.obstacle;
  const obstacle = sign === 'markerObstacleSign';
  return <View collapsable={false} style={{ width: 38, height: 38 }}><V3Icon name={asset} /><View style={{ position: 'absolute', left: obstacle ? 14 : 17.5, top: obstacle ? 14 : 10.5 }}><V3Icon name={sign} /></View></View>;
}

/** Atribusi wajib untuk data rute openrouteservice (berbasis OpenStreetMap). */
export function MapAttribution() {
  return <View pointerEvents="none" style={styles.attribution}><AppText variant="tiny" color={theme.colors.muted}>© openrouteservice, © OpenStreetMap</AppText></View>;
}

/** Region yang memuat semua titik, dengan zoom paling dekat MIN_FIT_DELTA. */
function regionFor(coordinates) {
  const lats = coordinates.map(point => point.latitude);
  const lons = coordinates.map(point => point.longitude);
  const [south, north, west, east] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  return {
    latitude: (south + north) / 2, longitude: (west + east) / 2,
    latitudeDelta: Math.max((north - south) * FIT_MARGIN, MIN_FIT_DELTA),
    longitudeDelta: Math.max((east - west) * FIT_MARGIN, MIN_FIT_DELTA),
  };
}

/**
 * Peta.
 * - `points`: [asal, tujuan]. Asal berupa titik bulat, tujuan berupa pin merah.
 * - `userLocation`: koordinat perangkat (titik biru).
 * - `selectedPoint`: titik yang sedang dipilih. Titik hasil ketukan pengguna (`source` map atau poi)
 *   tidak menggeser kamera, karena pengguna sudah melihatnya.
 * - `previews`: hasil pencarian yang belum dipilih; kamera menyesuaikan ke hasil itu.
 * - `focus`: `{ coordinate, delta, key }` untuk memindahkan kamera atas permintaan (tombol lokasi saya,
 *   tempat yang dipilih dari pencarian). Kamera bergerak setiap `key` berganti.
 * - `circle`: `{ center, radius }`, misalnya batas radius saksi untuk lokasi laporan.
 * - `fitIncludesUser`: false bila kamera tidak perlu memuat lokasi perangkat (mis. melihat tempat lain).
 */
export default function LiveMap({ incidents = [], points = [], userLocation, selectedPoint, onSelectIncident, onPick, routes = [], height = 230,
  attribution = false, overlay, previews = [], onPickPreview, circle, focus, fitIncludesUser = true }) {
  const ref = useRef(null);
  const [ready, setReady] = useState(false);
  const routeCoordinates = routes.flatMap(route => route.geometry || []);
  const previewCoordinates = previews.map(place => place?.coordinate).filter(isCoordinate);
  const userPicked = selectedPoint?.source === 'map' || selectedPoint?.source === 'poi';
  const context = (previewCoordinates.length
    ? previewCoordinates
    : [!userPicked && selectedPoint?.coordinate, ...points.map(point => point?.coordinate), ...incidents.map(item => item.coordinate), fitIncludesUser && userLocation]
  ).filter(isCoordinate);
  const start = context[0] || (isCoordinate(selectedPoint?.coordinate) ? selectedPoint.coordinate : DEFAULT_CENTER);
  const initialRegion = { ...start, latitudeDelta: DEFAULT_DELTA, longitudeDelta: DEFAULT_DELTA };
  const contextKey = JSON.stringify(context.slice(0, 60).map(point => [point.latitude.toFixed(5), point.longitude.toFixed(5)]));
  const routeKey = routes.map(route => `${route.id}:${route.geometry?.length || 0}`).join('|');

  useEffect(() => {
    if (!ready) return;
    if (routeCoordinates.length > 1) {
      ref.current?.fitToCoordinates(routeCoordinates, { edgePadding: { top: 50, right: 40, bottom: 40, left: 40 }, animated: true });
    } else if (context.length) ref.current?.animateToRegion(regionFor(context), 300);
  }, [ready, contextKey, routeKey]);

  useEffect(() => {
    if (ready && focus && isCoordinate(focus.coordinate)) {
      ref.current?.animateToRegion({ ...focus.coordinate, latitudeDelta: focus.delta ?? 0.01, longitudeDelta: focus.delta ?? 0.01 }, 350);
    }
  }, [ready, focus?.key]);

  const ordered = [...routes].sort((a, b) => Number(a.selected) - Number(b.selected));
  const [origin, destination] = points;
  return <View style={{ height, overflow: 'hidden' }}>
    <MapView onMapReady={() => setReady(true)} ref={ref} style={StyleSheet.absoluteFill} initialRegion={initialRegion} showsUserLocation={false}
      toolbarEnabled={false} showsMyLocationButton={false}
      onPress={event => onPick?.({ label: 'Titik yang dipilih', coordinate: event.nativeEvent.coordinate, source: 'map' })}
      onPoiClick={event => onPick?.({ label: event.nativeEvent.name?.replace(/\n/g, ' ') || 'Titik yang dipilih', coordinate: event.nativeEvent.coordinate, source: 'poi' })}>
      {ordered.filter(route => route.geometry?.length > 1).map(route => <Polyline key={route.id} coordinates={route.geometry}
        strokeWidth={route.selected ? 6 : 4} strokeColor={route.selected ? theme.colors.primary : '#9AA8C7'} zIndex={route.selected ? 2 : 1} tappable={Boolean(route.onPress)} onPress={route.onPress} />)}
      {incidents.filter(item => isCoordinate(item.coordinate)).map(item => <Marker key={item.id} coordinate={item.coordinate} title={item.locationLabel || item.typeLabel}
        onPress={event => { event.stopPropagation(); onSelectIncident?.(item); }}><IncidentMarker type={item.type} /></Marker>)}
      {isCoordinate(origin?.coordinate) && <Marker coordinate={origin.coordinate} title={origin.label || 'Asal'} anchor={{ x: 0.5, y: 0.5 }}><View collapsable={false} style={styles.origin} /></Marker>}
      {isCoordinate(destination?.coordinate) && <Marker coordinate={destination.coordinate} title={destination.label || 'Tujuan'} pinColor={theme.colors.danger} />}
      {isCoordinate(userLocation) && <Marker coordinate={userLocation} title="Lokasi Anda" anchor={{ x: 0.5, y: 0.5 }} tracksViewChanges={false}><View collapsable={false} style={styles.user} /></Marker>}
      {circle && isCoordinate(circle.center) && <Circle center={circle.center} radius={circle.radius} strokeWidth={2} strokeColor="rgba(61,86,214,0.55)" fillColor="rgba(61,86,214,0.08)" />}
      {previews.filter(place => isCoordinate(place?.coordinate)).map((place, index) => <Marker key={`preview-${index}-${place.label}`} coordinate={place.coordinate} title={place.label}
        anchor={{ x: 0.5, y: 0.5 }} onPress={event => { event.stopPropagation(); onPickPreview?.(place); }}><View collapsable={false} style={styles.preview} /></Marker>)}
      {isCoordinate(selectedPoint?.coordinate) && <Marker coordinate={selectedPoint.coordinate} title={selectedPoint.label || 'Titik yang dipilih'} pinColor={theme.colors.primary} />}
    </MapView>
    {overlay}
    {attribution && <MapAttribution />}
  </View>;
}

const styles = StyleSheet.create({
  preview: { width: 18, height: 18, borderRadius: 9, backgroundColor: '#7D8FBF', borderWidth: 3, borderColor: '#FFFFFF' },
  origin: { width: 16, height: 16, borderRadius: 8, backgroundColor: theme.colors.dark, borderWidth: 3, borderColor: '#FFFFFF' },
  user: { width: 18, height: 18, borderRadius: 9, backgroundColor: '#2F80ED', borderWidth: 3, borderColor: '#FFFFFF' },
  attribution: { position: 'absolute', left: 8, bottom: 8, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, backgroundColor: 'rgba(255,255,255,0.88)' },
});

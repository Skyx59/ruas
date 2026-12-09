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

function IncidentMarker({ type }) {
  const [asset, sign] = markerAssets[type] || markerAssets.obstacle;
  const obstacle = sign === 'markerObstacleSign';
  return <View collapsable={false} style={{ width: 38, height: 38 }}><V3Icon name={asset} /><View style={{ position: 'absolute', left: obstacle ? 14 : 17.5, top: obstacle ? 14 : 10.5 }}><V3Icon name={sign} /></View></View>;
}

/** Atribusi wajib untuk data rute openrouteservice (berbasis OpenStreetMap). */
export function MapAttribution() {
  return <View pointerEvents="none" style={styles.attribution}><AppText variant="tiny" color={theme.colors.muted}>© openrouteservice · © OpenStreetMap contributors</AppText></View>;
}

/** Titik pratinjau hasil pencarian: bulatan abu-biru kecil, berbeda dari pin titik pilihan. */
function PreviewMarker() {
  return <View collapsable={false} style={styles.preview} />;
}

/**
 * Peta. `previews` = hasil pencarian yang belum dipilih (ketuk untuk memilih, `onPickPreview`);
 * `circle` = `{ center, radius }`, misalnya batas radius saksi untuk lokasi laporan.
 */
export default function LiveMap({ incidents = [], points = [], selectedPoint, onSelectIncident, onPick, routes = [], height = 230, attribution = false, overlay, previews = [], onPickPreview, circle }) {
  const ref = useRef(null);
  const [ready, setReady] = useState(false);
  const routeCoordinates = routes.flatMap(route => route.geometry || []);
  const previewCoordinates = previews.map(place => place?.coordinate).filter(isCoordinate);
  // Saat ada pratinjau, peta menyesuaikan zoom ke hasil pencarian (dan titik pilihan bila ada).
  const coordinates = (previewCoordinates.length
    ? [selectedPoint?.coordinate, ...previewCoordinates]
    : [selectedPoint?.coordinate, ...points.map(point => point?.coordinate), ...incidents.map(item => item.coordinate), ...routeCoordinates]).filter(isCoordinate);
  const center = coordinates[0] || { latitude: -6.9147, longitude: 107.6098 };
  const region = { ...center, latitudeDelta: 0.04, longitudeDelta: 0.04 };
  const key = JSON.stringify(coordinates.slice(0, 40));
  useEffect(() => {
    if (!ready) return;
    if (coordinates.length > 1) ref.current?.fitToCoordinates(coordinates, { edgePadding: { top: 60, right: 40, bottom: 60, left: 40 }, animated: true });
    else ref.current?.animateToRegion(region, 250);
  }, [ready, key]);
  const ordered = [...routes].sort((a, b) => Number(a.selected) - Number(b.selected));
  return <View style={{ height, overflow: 'hidden' }}>
    <MapView onMapReady={() => setReady(true)} ref={ref} style={StyleSheet.absoluteFill} initialRegion={region} showsUserLocation={false}
      onPress={event => onPick?.({ label: 'Titik yang dipilih', coordinate: event.nativeEvent.coordinate, source: 'map' })}>
      {ordered.filter(route => route.geometry?.length > 1).map(route => <Polyline key={route.id} coordinates={route.geometry} strokeWidth={route.selected ? 5 : 4}
        strokeColor={route.selected ? theme.colors.primary : theme.colors.yellow} lineDashPattern={route.selected ? undefined : [8, 6]} zIndex={route.selected ? 2 : 1} />)}
      {incidents.filter(item => isCoordinate(item.coordinate)).map(item => <Marker key={item.id} coordinate={item.coordinate} title={item.locationLabel || item.typeLabel}
        onPress={event => { event.stopPropagation(); onSelectIncident?.(item); }}><IncidentMarker type={item.type} /></Marker>)}
      {points.filter(point => isCoordinate(point?.coordinate)).map((point, index) => <Marker key={`point-${index}`} coordinate={point.coordinate} title={point.label}
        pinColor={index ? theme.colors.danger : theme.colors.primary} />)}
      {circle && isCoordinate(circle.center) && <Circle center={circle.center} radius={circle.radius} strokeWidth={2} strokeColor="rgba(61,86,214,0.55)" fillColor="rgba(61,86,214,0.08)" />}
      {previews.filter(place => isCoordinate(place?.coordinate)).map((place, index) => <Marker key={`preview-${index}-${place.label}`} coordinate={place.coordinate} title={place.label}
        anchor={{ x: 0.5, y: 0.5 }} onPress={event => { event.stopPropagation(); onPickPreview?.(place); }}><PreviewMarker /></Marker>)}
      {isCoordinate(selectedPoint?.coordinate) && <Marker coordinate={selectedPoint.coordinate} title={selectedPoint.label || 'Titik yang dipilih'} pinColor={theme.colors.primary} />}
    </MapView>
    {overlay}
    {attribution && <MapAttribution />}
  </View>;
}

const styles = StyleSheet.create({
  preview: { width: 18, height: 18, borderRadius: 9, backgroundColor: '#7D8FBF', borderWidth: 3, borderColor: '#FFFFFF' },
  attribution: { position: 'absolute', right: 8, bottom: 8, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, backgroundColor: 'rgba(255,255,255,0.88)' },
});

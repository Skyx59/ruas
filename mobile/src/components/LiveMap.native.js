import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import MapView, { Marker, Polyline } from 'react-native-maps';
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

export default function LiveMap({ incidents = [], points = [], selectedPoint, onSelectIncident, onPick, routes = [], height = 230, attribution = false, overlay }) {
  const ref = useRef(null);
  const [ready, setReady] = useState(false);
  const routeCoordinates = routes.flatMap(route => route.geometry || []);
  const coordinates = [selectedPoint?.coordinate, ...points.map(point => point?.coordinate), ...incidents.map(item => item.coordinate), ...routeCoordinates].filter(isCoordinate);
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
      {isCoordinate(selectedPoint?.coordinate) && <Marker coordinate={selectedPoint.coordinate} title={selectedPoint.label || 'Titik yang dipilih'} pinColor={theme.colors.primary} />}
    </MapView>
    {overlay}
    {attribution && <MapAttribution />}
  </View>;
}

const styles = StyleSheet.create({
  attribution: { position: 'absolute', right: 8, bottom: 8, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 8, backgroundColor: 'rgba(255,255,255,0.88)' },
});

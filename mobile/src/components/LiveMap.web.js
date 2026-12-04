import { View } from 'react-native';
import { AppText, TextLink, layout } from './ui';
import { theme } from '../theme';

export function MapAttribution() {
  return <AppText variant="tiny" color={theme.colors.muted}>© openrouteservice · © OpenStreetMap contributors</AppText>;
}

/** Pratinjau web tidak memuat peta interaktif; daftar kejadian tetap bisa dipilih. */
export default function LiveMap({ incidents = [], onSelectIncident, height = 230, attribution = false, overlay }) {
  return <View style={{ height, minHeight: 140, padding: 16, gap: 10, backgroundColor: theme.colors.soft, justifyContent: 'center' }}>
    {overlay}
    <AppText variant="label">Peta interaktif tersedia di Android dan iOS.</AppText>
    <AppText variant="caption" color={theme.colors.muted}>Buka RUAS di Expo Go untuk memilih titik di peta.</AppText>
    <View style={layout.group}>{incidents.slice(0, 6).map(item => <TextLink key={item.id} onPress={() => onSelectIncident?.(item)}>{item.typeLabel} · {item.locationLabel || 'Lokasi kejadian'}</TextLink>)}</View>
    {attribution && <MapAttribution />}
  </View>;
}

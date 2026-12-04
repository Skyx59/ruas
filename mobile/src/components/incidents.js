import { Pressable, View } from 'react-native';
import { theme } from '../theme';
import { formatDistance, formatMoment, relativeTime } from '../utils/format';
import { AppText, Badge, Button, Card, Icon, layout } from './ui';

export const typeVisuals = {
  flood: { icon: 'droplet', color: '#B7791F', background: '#FFF4D6' },
  traffic: { icon: 'truck', color: theme.colors.danger, background: theme.colors.dangerSoft },
  obstacle: { icon: 'alert-octagon', color: '#C77D16', background: '#FFF0DB' },
};

export function TypeIcon({ type, size = 44 }) {
  const visual = typeVisuals[type] || typeVisuals.obstacle;
  return <View style={{ width: size, height: size, borderRadius: 12, backgroundColor: visual.background, alignItems: 'center', justifyContent: 'center' }}><Icon name={visual.icon} size={size * 0.45} color={visual.color} /></View>;
}

export function StatusBadge({ incident }) {
  return <Badge tone={incident.statusTone}>{incident.statusLabel}</Badge>;
}

/** Kartu kejadian di Home "Sekitar Anda". */
export function IncidentCard({ incident, onPress }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={`${incident.typeLabel}, ${incident.statusLabel}`} onPress={onPress}>
    <Card style={{ width: 232, gap: 12 }}>
      <View style={layout.row}>
        <TypeIcon type={incident.type} />
        <View style={layout.flex}>
          <AppText variant="heading" numberOfLines={1}>{incident.typeLabel}</AppText>
          <AppText variant="tiny" color={theme.colors.muted} numberOfLines={1}>{incident.locationLabel || 'Lokasi kejadian'}{incident.distanceMeters != null ? ` · ${formatDistance(incident.distanceMeters)}` : ''}</AppText>
        </View>
      </View>
      <View style={layout.between}><StatusBadge incident={incident} /><AppText variant="tiny" color={theme.colors.muted}>{relativeTime(incident.lastActivityAt)}</AppText></View>
    </Card>
  </Pressable>;
}

/** Lembar kejadian di Peta (Figma 02). */
export function IncidentSheet({ incident, onDetail }) {
  return <Card style={{ gap: 12, padding: 16, borderRadius: 18 }}>
    <View style={{ width: 40, height: 4, borderRadius: 3, backgroundColor: theme.colors.border, alignSelf: 'center', marginTop: -6 }} />
    <View style={layout.row}>
      <TypeIcon type={incident.type} size={48} />
      <View style={[layout.flex, { gap: 2 }]}>
        <AppText variant="heading" numberOfLines={2}>{incident.typeLabel}{incident.locationLabel ? ` di ${incident.locationLabel}` : ''}</AppText>
        <AppText variant="tiny" color={theme.colors.muted}>Keparahan {incident.severityLabel.toLowerCase()} · dilaporkan {relativeTime(incident.createdAt)}</AppText>
      </View>
    </View>
    <View style={[layout.row, { gap: 8 }]}>
      <StatusBadge incident={incident} />
      {incident.expiresAt && <Badge tone="muted">Berlaku s.d. {formatMoment(incident.expiresAt)}</Badge>}
    </View>
    <View style={layout.between}>
      <AppText variant="caption" color={theme.colors.muted}>{incident.reportCount} warga melapor</AppText>
      <Button title="Lihat detail" small onPress={onDetail} />
    </View>
  </Card>;
}

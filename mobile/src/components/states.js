import { ActivityIndicator, Animated, StyleSheet, View } from 'react-native';
import { isUnavailable } from '../services/createApiClient';
import { theme } from '../theme';
import { AppText, Button, Card, Icon, TextLink, layout } from './ui';
import { useEntrance, usePulse } from './motion';

/** Keadaan memuat (Figma 18): blok abu berdenyut (kerangka isi) dengan ikon muat dan teks yang tetap terbaca. */
export function LoadingState({ message = 'Memuat data…', height = 160 }) {
  const pulse = usePulse();
  return <View accessibilityRole="progressbar" accessibilityLabel={message} style={{ minHeight: height, borderRadius: 18, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', gap: 10, padding: 16 }}>
    <Animated.View style={[StyleSheet.absoluteFill, { backgroundColor: '#DCE4F3' }, pulse]} />
    <ActivityIndicator color={theme.colors.muted} />
    <AppText variant="caption" color={theme.colors.muted}>{message}</AppText>
  </View>;
}

/** Keadaan gagal (Figma 19): ikon, judul, penjelasan, tombol Coba lagi, dan kode error. */
export function ErrorState({ error, title = 'Data belum bisa dimuat', onRetry, compact = false }) {
  const code = error?.code || (error?.status ? `HTTP ${error.status}` : null);
  const entrance = useEntrance();
  return <Animated.View style={[layout.center, { gap: 10, paddingVertical: compact ? 16 : 40, paddingHorizontal: 16 }, entrance]}>
    <View style={{ width: 64, height: 64, borderRadius: 32, backgroundColor: theme.colors.dangerSoft, alignItems: 'center', justifyContent: 'center' }}><Icon name={isUnavailable(error) ? 'wifi-off' : 'alert-triangle'} size={26} color={theme.colors.danger} /></View>
    <AppText variant="heading" style={{ textAlign: 'center' }}>{title}</AppText>
    <AppText variant="caption" color={theme.colors.muted} style={{ textAlign: 'center' }}>{error?.message || 'Terjadi kesalahan.'}</AppText>
    {onRetry && <Button title="Coba lagi" variant="outline" small onPress={onRetry} style={{ alignSelf: 'center' }} />}
    {code && <AppText variant="tiny" color={theme.colors.muted}>Kode: {code}</AppText>}
  </Animated.View>;
}

/** Data kosong (Figma 20): ikon dalam kotak, judul, keterangan, dan aksi opsional. */
export function EmptyState({ icon = 'inbox', title, detail, action, onAction }) {
  const entrance = useEntrance();
  return <Animated.View style={entrance}><Card style={{ alignItems: 'center', gap: 10, paddingVertical: 24 }}>
    <View style={{ width: 62, height: 62, borderRadius: 18, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><Icon name={icon} size={26} /></View>
    <AppText variant="heading" style={{ textAlign: 'center' }}>{title}</AppText>
    {detail && <AppText variant="caption" color={theme.colors.muted} style={{ textAlign: 'center' }}>{detail}</AppText>}
    {action && <Button title={action} small onPress={onAction} style={{ alignSelf: 'center' }} />}
  </Card></Animated.View>;
}

/** Banner layanan mitra tidak tersedia (Figma 20): kuning, ikon wifi-off, keterangan sumber data. Masuk dengan bergeser dari atas. */
export function PartnerBanner({ title, detail, onRetry }) {
  const entrance = useEntrance(12);
  return <Animated.View accessibilityRole="alert" style={[{ flexDirection: 'row', gap: 10, padding: 12, borderRadius: 13, backgroundColor: theme.colors.warningSoft, alignItems: 'flex-start' }, entrance]}>
    <Icon name="wifi-off" size={18} color={theme.colors.warningText} style={{ marginTop: 1 }} />
    <View style={layout.flex}>
      <AppText variant="label" color={theme.colors.warningText}>{title}</AppText>
      {detail && <AppText variant="tiny" color={theme.colors.warningText}>{detail}</AppText>}
    </View>
    {onRetry && <TextLink onPress={onRetry} color={theme.colors.warningText}>Coba lagi</TextLink>}
  </Animated.View>;
}

/**
 * Menampilkan keadaan sebuah resource: memuat, gagal (dengan Coba lagi), kosong, atau isi.
 * Untuk layanan mitra (`partner`), kegagalan karena layanan tidak tersedia tampil sebagai banner.
 */
export function ResourceView({ resource, loading, errorTitle, empty, isEmpty, partner, children }) {
  if (resource.status === 'loading' && resource.data === undefined) return loading || <LoadingState />;
  if (resource.status === 'error' && resource.data === undefined) {
    if (partner && isUnavailable(resource.error)) return <PartnerBanner title={`${partner} tidak dapat dihubungi`} detail={resource.error.message} onRetry={resource.reload} />;
    return <ErrorState error={resource.error} title={errorTitle} onRetry={resource.reload} />;
  }
  if (resource.data === undefined) return null;
  if (empty && (isEmpty ? isEmpty(resource.data) : Array.isArray(resource.data) && resource.data.length === 0)) return empty;
  return children(resource.data);
}

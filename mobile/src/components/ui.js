import { useContext, useState } from 'react';
import { useNavigation } from '@react-navigation/native';
import { BottomTabBarHeightContext } from '@react-navigation/bottom-tabs';
import { ActivityIndicator, Animated, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { KeyboardAvoidingView, KeyboardAwareScrollView, KeyboardStickyView } from 'react-native-keyboard-controller';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { LinearGradient } from 'expo-linear-gradient';
import Feather from '@expo/vector-icons/Feather';
import MaterialCommunityIcons from '@expo/vector-icons/MaterialCommunityIcons';
import { theme } from '../theme';
import Logo from './Logo';
import { usePop, useShake } from './motion';

/** Ikon Feather. Ikon yang tidak ada di Feather (mobil, pejalan kaki) memakai awalan `mci:`. */
export function Icon({ name, size = 20, color = theme.colors.primary, style }) {
  if (name?.startsWith('mci:')) return <MaterialCommunityIcons name={name.slice(4)} size={size} color={color} style={style} />;
  return <Feather name={name} size={size} color={color} style={style} />;
}

export function AppText({ children, variant = 'body', color, style, ...props }) {
  // Ukuran huruf khusus tanpa lineHeight akan mewarisi lineHeight varian yang lebih kecil,
  // sehingga huruf terpotong atas-bawah. Tinggi baris disesuaikan otomatis.
  const override = StyleSheet.flatten(style) || {};
  const fit = override.fontSize && !override.lineHeight ? { lineHeight: Math.round(override.fontSize * 1.3) } : null;
  return <Text {...props} style={[styles.text, textVariants[variant], color && { color }, style, fit]}>{children}</Text>;
}

/**
 * Kerangka layar. Keyboard ditangani react-native-keyboard-controller: isi digulir mengikuti
 * animasi keyboard sehingga field yang aktif tetap terlihat di atas keyboard dan footer, dan
 * footer (mis. tombol Kirim) naik bersama keyboard. Bekerja juga pada Android edge-to-edge,
 * tempat jendela tidak lagi mengecil saat keyboard muncul.
 */
export function Screen({ children, contentStyle, scroll = true, footer, refreshControl }) {
  const navigation = useNavigation();
  const isTab = navigation.getState?.()?.type === 'tab';
  const insets = useSafeAreaInsets();
  const tabBarHeight = useContext(BottomTabBarHeightContext) ?? 0;
  const [footerHeight, setFooterHeight] = useState(0);
  // Jarak footer ke tepi bawah layar: tinggi tab bar di layar tab, atau area aman bawah di layar lain.
  // Tinggi keyboard dihitung dari tepi bawah layar, jadi jarak ini dikurangkan agar footer menempel
  // tepat di atas keyboard. Nilainya diambil langsung, tidak diukur dari posisi di window, karena di
  // Android edge-to-edge tinggi window bisa berbeda dari tinggi layar yang dipakai keyboard.
  const footerGap = isTab ? tabBarHeight : insets.bottom;
  function measureFooter(event) {
    setFooterHeight(event.nativeEvent.layout.height);
  }
  const edges = isTab ? ['top', 'left', 'right'] : ['top', 'left', 'right', 'bottom'];
  if (!scroll) {
    // Layar tanpa gulir (peta, pemilih lokasi, obrolan sertifikasi): isi dan footer berada dalam satu
    // KeyboardAvoidingView, jadi keduanya naik bersama dan bagian bawah isi tidak tertutup footer.
    return <SafeAreaView edges={edges} style={styles.screen}>
      <KeyboardAvoidingView behavior="padding" automaticOffset style={styles.flex}>
        <View style={[styles.content, styles.flex, contentStyle]}>{children}</View>
        {footer && <View style={styles.footer}>{footer}</View>}
      </KeyboardAvoidingView>
    </SafeAreaView>;
  }
  return <SafeAreaView edges={edges} style={styles.screen}>
    <View style={styles.flex}>
      <KeyboardAwareScrollView bottomOffset={footer ? footerHeight + 16 : 24} refreshControl={refreshControl} keyboardDismissMode="on-drag" showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled" contentContainerStyle={[styles.content, contentStyle]}>{children}</KeyboardAwareScrollView>
    </View>
    {footer && <KeyboardStickyView offset={{ closed: 0, opened: footerGap }}>
      <View onLayout={measureFooter} style={styles.footer}>{footer}</View>
    </KeyboardStickyView>}
  </SafeAreaView>;
}

/** Judul halaman. Dengan `navigation`, tombol kembali ditampilkan seperti di Figma. */
export function Header({ title, subtitle, navigation, trailing, brand = false }) {
  return <View style={styles.header}>
    {navigation && <Pressable accessibilityRole="button" accessibilityLabel="Kembali" onPress={() => navigation.goBack()} hitSlop={8} style={styles.backButton}><Icon name="chevron-left" size={22} color={theme.colors.dark} /></Pressable>}
    <View style={[styles.flex, { gap: 3 }]}>
      {brand && <View style={styles.row}><Logo size={16} /><AppText variant="tinyStrong" color={theme.colors.primary} style={{ letterSpacing: 1 }}>RUAS</AppText></View>}
      <AppText variant={navigation ? 'heading' : 'title'} color={theme.colors.dark} style={navigation && { fontSize: 19, lineHeight: 25, fontFamily: theme.fonts.bold }}>{title}</AppText>
      {subtitle ? <AppText variant="caption" color={theme.colors.muted}>{subtitle}</AppText> : null}
    </View>
    {trailing}
  </View>;
}

export function IconButton({ icon, onPress, accessibilityLabel, filled = false, dot = false }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel} onPress={onPress} hitSlop={6} style={[styles.iconButton, filled && { backgroundColor: theme.colors.primary, borderColor: theme.colors.primary }]}>
    <Icon name={icon} size={20} color={filled ? theme.colors.surface : theme.colors.dark} />
    {dot && <View style={styles.dot} />}
  </Pressable>;
}

export function Card({ children, style }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function GradientCard({ children, colors = [theme.colors.dark, '#2B4795'], style }) {
  return <LinearGradient colors={colors} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={[styles.gradient, style]}>{children}</LinearGradient>;
}

export function Button({ title, onPress, variant = 'primary', busy = false, disabled = false, small = false, icon, style, accessibilityLabel }) {
  const outline = variant === 'outline';
  const danger = variant === 'danger';
  const ghost = variant === 'ghost';
  const dangerFilled = variant === 'dangerFilled';
  const neutral = variant === 'neutral';
  const dark = variant === 'dark';
  const color = outline || ghost ? theme.colors.primary : danger ? theme.colors.danger : neutral ? theme.colors.text : theme.colors.surface;
  return <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel || title} accessibilityState={{ disabled: disabled || busy, busy }} disabled={disabled || busy} onPress={onPress}
    style={({ pressed }) => [styles.button, outline && styles.buttonOutline, danger && styles.buttonDanger, ghost && styles.buttonGhost, dangerFilled && styles.buttonDangerFilled, neutral && styles.buttonOutline, dark && { backgroundColor: theme.colors.dark }, small && styles.buttonSmall, (disabled || busy) && { opacity: 0.55 }, pressed && { opacity: 0.8 }, style]}>
    {busy ? <ActivityIndicator size="small" color={color} /> : icon ? <Icon name={icon} size={small ? 15 : 18} color={color} /> : null}
    <AppText variant={small ? 'tinyStrong' : 'button'} color={color}>{busy ? 'Memproses…' : title}</AppText>
  </Pressable>;
}

export function TextLink({ children, onPress, color = theme.colors.primary, style, disabled = false }) {
  return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} hitSlop={8} style={[style, disabled && { opacity: 0.5 }]}><AppText variant="tinyStrong" color={color}>{children}</AppText></Pressable>;
}

export function SectionHeading({ children, action, onAction, right }) {
  return <View style={styles.between}>
    <AppText variant="heading" color={theme.colors.dark}>{children}</AppText>
    {right}
    {action && <Pressable accessibilityRole="button" accessibilityLabel={action} onPress={onAction} hitSlop={10} style={styles.sectionAction}>
      <AppText variant="caption" color={theme.colors.primary} style={{ fontFamily: theme.fonts.medium }}>{action}</AppText>
      <Icon name="chevron-right" size={16} color={theme.colors.primary} />
    </Pressable>}
  </View>;
}

export function Field({ label, error, password = false, icon, style, inputStyle, rowStyle, hint, ...props }) {
  const [visible, setVisible] = useState(false);
  return <View style={[styles.fieldGroup, style]}>
    {label && <AppText variant="label">{label}</AppText>}
    <View style={[styles.inputRow, rowStyle, error && { borderColor: theme.colors.danger }]}>
      {icon && <Icon name={icon} size={18} color={theme.colors.muted} />}
      <TextInput {...props} accessibilityLabel={props.accessibilityLabel || label || props.placeholder} placeholderTextColor={theme.colors.muted} secureTextEntry={password && !visible} style={[styles.input, inputStyle]} />
      {password && <Pressable accessibilityRole="button" accessibilityLabel={visible ? 'Sembunyikan password' : 'Tampilkan password'} onPress={() => setVisible(value => !value)} hitSlop={10}><Icon name={visible ? 'eye-off' : 'eye'} size={19} color={theme.colors.muted} /></Pressable>}
    </View>
    {hint}
    <Feedback message={error} />
  </View>;
}

/** Pilihan berbentuk pil (filter, preferensi, keparahan). */
export function Chips({ options, value, onChange, tone = 'primary', scroll = false }) {
  const palettes = {
    primary: [theme.colors.primary, theme.colors.surface, theme.colors.primary],
    warning: [theme.colors.warningSoft, '#85590F', theme.colors.yellow],
    // Keparahan bertingkat seperti lampu lalu lintas: ringan hijau, sedang kuning, berat merah
    // (latar, teks dengan kontras ≥ 4,5:1, garis).
    low: [theme.colors.successSoft, theme.colors.success, '#4CAF7A'],
    medium: [theme.colors.warningSoft, theme.colors.warningText, theme.colors.yellow],
    high: [theme.colors.dangerSoft, theme.colors.dangerText, theme.colors.danger],
  };
  const items = options.map(option => {
    const key = typeof option === 'string' ? option : option.value;
    const label = typeof option === 'string' ? option : option.label;
    const selected = key === value;
    const palette = palettes[option.tone || tone] || palettes.primary;
    return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ selected }} key={key} onPress={() => onChange(key)} style={[styles.chip, !scroll && styles.flex, selected && { backgroundColor: palette[0], borderColor: palette[2] }]}>
      <AppText variant="tinyStrong" color={selected ? palette[1] : theme.colors.text}>{label}</AppText>
    </Pressable>;
  });
  // ScrollView horizontal ikut membesar mengisi ruang di dalam kolom flex (misalnya layar Peta),
  // sehingga chip meregang ke bawah. flexGrow 0 menjaga tingginya setinggi chip.
  return scroll
    ? <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipScroll} contentContainerStyle={[styles.chips, styles.chipScrollContent]}>{items}</ScrollView>
    : <View style={styles.chips}>{items}</View>;
}

/** Kontrol tersegmentasi (Kendaraan / Jalan kaki). */
export function Segmented({ options, value, onChange }) {
  return <View style={styles.segmented}>{options.map(option => {
    const selected = option.value === value;
    return <Pressable key={option.value} accessibilityRole="button" accessibilityState={{ selected }} onPress={() => onChange(option.value)} style={[styles.segment, selected && styles.segmentSelected]}>
      {option.icon && <Icon name={option.icon} size={17} color={selected ? theme.colors.surface : theme.colors.muted} />}
      <AppText variant="tinyStrong" color={selected ? theme.colors.surface : theme.colors.text}>{option.label}</AppText>
    </Pressable>;
  })}</View>;
}

// Teks badge berukuran 11 px, jadi setiap pasangan latar dan teks dijaga kontrasnya ≥ 4,5:1 (WCAG AA).
const badgePalette = {
  primary: [theme.colors.soft, theme.colors.primary],
  primarySolid: [theme.colors.primary, theme.colors.surface],
  neutral: ['#E8EEF8', '#4A5B78'],
  success: [theme.colors.successSoft, theme.colors.success],
  warning: [theme.colors.warningSoft, theme.colors.warningText],
  danger: [theme.colors.dangerSoft, theme.colors.dangerText],
  muted: ['#EEF1F6', '#56667D'],
  aged: ['#F3EEE8', '#6E5B47'],
  plus: [theme.colors.yellow, theme.colors.dark],
  light: ['rgba(255,255,255,0.92)', theme.colors.primary],
};

/** Label status kecil. `icon` (Feather) membedakan status bertone sama, mis. Selesai dan Kedaluwarsa. */
export function Badge({ children, tone = 'primary', icon, style }) {
  const palette = badgePalette[tone] || badgePalette.primary;
  return <View style={[styles.badge, icon && styles.badgeWithIcon, { backgroundColor: palette[0] }, style]}>
    {icon && <Icon name={icon} size={11} color={palette[1]} />}
    <AppText variant="tinyStrong" color={palette[1]}>{children}</AppText>
  </View>;
}

export function Notice({ title, detail, icon = 'info', tone = 'primary', onPress, trailing }) {
  const palette = { primary: [theme.colors.soft, theme.colors.primary], warning: [theme.colors.warningSoft, theme.colors.warningText], danger: [theme.colors.dangerSoft, theme.colors.dangerText], success: [theme.colors.successSoft, theme.colors.success] }[tone];
  const content = <View style={[styles.notice, { backgroundColor: palette[0] }]}>
    {icon ? <Icon name={icon} size={18} color={palette[1]} style={{ marginTop: 1 }} /> : null}
    <View style={styles.flex}>
      {title && <AppText variant="label" color={tone === 'primary' ? theme.colors.dark : palette[1]}>{title}</AppText>}
      {detail && <AppText variant="tiny" color={tone === 'primary' ? theme.colors.muted : palette[1]} style={title && { marginTop: 2 }}>{detail}</AppText>}
    </View>
    {trailing || (onPress && <Icon name="chevron-right" size={18} color={theme.colors.muted} />)}
  </View>;
  return onPress ? <Pressable accessibilityRole="button" onPress={onPress}>{content}</Pressable> : content;
}

/** Pesan di bawah field/tombol. Galat bergetar singkat saat muncul; berhasil diawali tanda centang. */
export function Feedback({ message, neutral = false, success = false }) {
  const error = !success && !neutral;
  const shake = useShake(message, error);
  const pop = usePop(success ? message : null);
  if (!message) return null;
  const color = success ? theme.colors.success : neutral ? theme.colors.muted : theme.colors.danger;
  if (success) return <View style={styles.row} accessibilityLiveRegion="polite">
    <Animated.View style={pop}><Icon name="check-circle" size={16} color={color} /></Animated.View>
    <AppText variant="caption" color={color} style={styles.flex}>{message}</AppText>
  </View>;
  return <Animated.View style={error ? shake : null}><AppText accessibilityLiveRegion="polite" variant="caption" color={color}>{message}</AppText></Animated.View>;
}

export function ProgressBar({ value, max, color = theme.colors.primary, track = theme.colors.border, height = 6 }) {
  const ratio = Number.isFinite(value) && Number.isFinite(max) && max > 0 ? Math.min(1, Math.max(0, value / max)) : 0;
  return <View style={{ height, borderRadius: height, backgroundColor: track, overflow: 'hidden' }}><View style={{ width: `${ratio * 100}%`, height, backgroundColor: color, borderRadius: height }} /></View>;
}

export function Avatar({ label, size = 40, tone = 'primary' }) {
  const palette = tone === 'warning' ? [theme.colors.warningSoft, theme.colors.warning] : tone === 'dark' ? [theme.colors.primary, theme.colors.surface] : [theme.colors.soft, theme.colors.primary];
  return <View style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: palette[0], alignItems: 'center', justifyContent: 'center', borderWidth: 2, borderColor: theme.colors.surface }}>
    <AppText style={{ fontFamily: theme.fonts.bold, fontSize: size * 0.36, color: palette[1] }}>{label}</AppText>
  </View>;
}

/** Baris menu dengan ikon kotak, judul, keterangan, dan chevron (Profil, Moderator). */
export function MenuRow({ icon, title, description, onPress, trailing, tone = 'primary', last = false }) {
  const palette = tone === 'danger' ? [theme.colors.dangerSoft, theme.colors.danger] : [theme.colors.soft, theme.colors.primary];
  return <Pressable accessibilityRole="button" onPress={onPress} style={[styles.menuRow, !last && styles.menuDivider]}>
    <View style={[styles.menuIcon, { backgroundColor: palette[0] }]}><Icon name={icon} size={18} color={palette[1]} /></View>
    <View style={[styles.flex, { gap: 2 }]}><AppText variant="label">{title}</AppText>{description ? <AppText variant="tiny" color={theme.colors.muted}>{description}</AppText> : null}</View>
    {trailing}
    <Icon name="chevron-right" size={18} color={theme.colors.muted} />
  </Pressable>;
}

export function Divider() {
  return <View style={layout.divider} />;
}

/** Baris label-nilai di kartu informasi (Detail Kejadian, Pembayaran). */
export function InfoRow({ label, value, children, strong = false, last = false }) {
  return <><View style={[styles.between, { minHeight: 34 }]}><AppText variant="caption" color={strong ? theme.colors.text : theme.colors.muted} style={strong && { fontFamily: theme.fonts.semibold }}>{label}</AppText>{children || <AppText variant="label">{value}</AppText>}</View>{!last && <Divider />}</>;
}

export const layout = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  between: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  flex: { flex: 1 },
  group: { gap: 10 },
  section: { gap: 12 },
  divider: { height: 1, backgroundColor: theme.colors.border },
  center: { alignItems: 'center', justifyContent: 'center' },
});

const textVariants = StyleSheet.create({
  title: { fontFamily: theme.fonts.bold, fontSize: 24, lineHeight: 31, color: theme.colors.dark },
  heading: { fontFamily: theme.fonts.semibold, fontSize: 16, lineHeight: 22 },
  body: { fontFamily: theme.fonts.regular, fontSize: 13, lineHeight: 20 },
  label: { fontFamily: theme.fonts.semibold, fontSize: 13, lineHeight: 18 },
  caption: { fontFamily: theme.fonts.regular, fontSize: 12, lineHeight: 18 },
  tiny: { fontFamily: theme.fonts.regular, fontSize: 11, lineHeight: 16 },
  tinyStrong: { fontFamily: theme.fonts.semibold, fontSize: 11, lineHeight: 16 },
  button: { fontFamily: theme.fonts.semibold, fontSize: 14, lineHeight: 19 },
  number: { fontFamily: theme.fonts.bold, fontSize: 22, lineHeight: 28 },
});

const styles = StyleSheet.create({
  text: { color: theme.colors.text, flexShrink: 1 },
  flex: { flex: 1 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  between: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  screen: { flex: 1, backgroundColor: theme.colors.background },
  content: { paddingHorizontal: 16, paddingTop: 12, paddingBottom: 24, gap: 14, flexGrow: 1 },
  footer: { paddingHorizontal: 16, paddingTop: 8, paddingBottom: 12, gap: 8, backgroundColor: theme.colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 2 },
  backButton: { width: 40, height: 40, borderRadius: 12, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' },
  iconButton: { width: 42, height: 42, borderRadius: 13, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' },
  dot: { position: 'absolute', top: 9, right: 10, width: 7, height: 7, borderRadius: 4, backgroundColor: theme.colors.danger },
  card: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 14, padding: 14, gap: 10 },
  gradient: { padding: 16, borderRadius: 18, overflow: 'hidden' },
  button: { minHeight: 48, borderRadius: 13, backgroundColor: theme.colors.primary, paddingHorizontal: 14, paddingVertical: 12, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 8 },
  buttonOutline: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  buttonDanger: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.danger },
  buttonGhost: { backgroundColor: theme.colors.soft },
  buttonDangerFilled: { backgroundColor: theme.colors.danger },
  buttonSmall: { minHeight: 34, paddingVertical: 6, paddingHorizontal: 12, borderRadius: 10, alignSelf: 'flex-start' },
  fieldGroup: { gap: 8 },
  inputRow: { minHeight: 50, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, borderRadius: 13, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 10 },
  input: { flex: 1, minWidth: 0, minHeight: 48, paddingVertical: 12, color: theme.colors.text, fontSize: 13, fontFamily: theme.fonts.regular, outlineStyle: 'none' },
  chips: { flexDirection: 'row', gap: 8 },
  chipScroll: { flexGrow: 0, flexShrink: 0 },
  chipScrollContent: { alignItems: 'center', paddingRight: 16 },
  chip: { minHeight: 38, borderRadius: 19, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 },
  segmented: { flexDirection: 'row', flex: 1, padding: 3, borderRadius: 13, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface },
  segment: { flex: 1, minHeight: 38, borderRadius: 10, flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center' },
  segmentSelected: { backgroundColor: theme.colors.primary },
  sectionAction: { flexDirection: 'row', alignItems: 'center', gap: 2 },
  badge: { paddingHorizontal: 10, paddingVertical: 3, borderRadius: 12, alignSelf: 'flex-start' },
  badgeWithIcon: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  notice: { flexDirection: 'row', gap: 10, padding: 12, borderRadius: 13, alignItems: 'flex-start' },
  menuRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12 },
  menuDivider: { borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  menuIcon: { width: 38, height: 38, borderRadius: 11, alignItems: 'center', justifyContent: 'center' },
});

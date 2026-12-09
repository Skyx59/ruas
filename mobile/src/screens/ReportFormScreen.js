import { useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';
import { AppText, Button, Card, Chips, Feedback, Field, Header, Icon, Notice, ProgressBar, Screen, TextLink, layout } from '../components/ui';
import { TypeIcon } from '../components/incidents';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { incidentTypes, severityLevels } from '../services/ruasAdapter';
import { getDeviceLocation } from '../services/deviceLocation';
import { DESCRIPTION_MAX, validateReport } from '../utils/validation';
import { formatTime } from '../utils/format';
import { theme } from '../theme';

export default function ReportFormScreen({ navigation }) {
  const { reportLocation, setReportLocation, signedIn, deviceLocation } = useAppContext();
  const [type, setType] = useState('flood');
  const [severity, setSeverity] = useState('medium');
  const [description, setDescription] = useState('');
  const [errors, setErrors] = useState({});
  const [sent, setSent] = useState('');
  const action = useAction();
  const gps = useAction();
  const credibility = useResource(() => ruas.credibility(), [signedIn], { enabled: signedIn });
  const quota = credibility.data?.reportQuota;
  const exhausted = quota?.remaining === 0;
  const certified = credibility.data && credibility.data.tier !== 'baru';

  // Lokasi kejadian langsung diisi posisi GPS saat ini (bila sudah ada); pengguna tetap bisa mengubahnya.
  useEffect(() => {
    if (!reportLocation && deviceLocation?.coordinate) setReportLocation(deviceLocation);
  }, [reportLocation, deviceLocation, setReportLocation]);

  function submit() {
    setSent('');
    const draft = { location: reportLocation, type, severity, description };
    const next = validateReport(draft);
    setErrors(next);
    // Pesan pertama juga ditampilkan di dekat tombol, karena isian yang salah bisa berada di luar layar.
    if (Object.keys(next).length) return action.setMessage(Object.values(next)[0]);
    action.run(() => ruas.createReport(draft), report => {
      setDescription('');
      setReportLocation(null);
      credibility.reload();
      if (report.incidentId) navigation.navigate('DetailKejadian', { incidentId: report.incidentId });
      else setSent('Laporan diterima. Laporan ini belum digabungkan ke kejadian.');
    });
  }

  const severityHint = severityLevels.find(level => level.value === severity)?.hint;
  return <Screen footer={<>
    {signedIn && quota?.limit != null && <View style={{ gap: 6 }}>
      <View style={layout.between}><AppText variant="tiny" color={theme.colors.muted}>Kuota laporan jam ini</AppText><AppText variant="tinyStrong">{quota.remaining} dari {quota.limit} tersisa</AppText></View>
      <ProgressBar value={quota.remaining} max={quota.limit} />
      {exhausted && quota.resetsAt && <AppText variant="tiny" color={theme.colors.danger}>Kuota terisi lagi pukul {formatTime(quota.resetsAt)}.</AppText>}
    </View>}
    <Feedback message={action.message} />
    <Feedback message={sent} success />
    {signedIn ? <Button title="Kirim laporan" onPress={submit} busy={action.busy} disabled={exhausted} />
      : <Button title="Masuk untuk mengirim laporan" onPress={() => navigation.navigate('Login')} />}
  </>}>
    <Header title="Lapor Kondisi Jalan" subtitle="Bantu warga lain memilih rute yang aman" />

    <Card style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <View style={{ width: 54, height: 54, borderRadius: 12, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><Icon name="map-pin" size={24} color={theme.colors.danger} /></View>
      <View style={[layout.flex, { gap: 2 }]}>
        <AppText variant="tiny" color={theme.colors.muted}>Lokasi kejadian</AppText>
        <AppText variant="label" numberOfLines={2}>{reportLocation?.label || 'Belum dipilih'}</AppText>
        {reportLocation?.accuracy != null ? <AppText variant="tiny" color={theme.colors.success}>Akurasi GPS {reportLocation.accuracy} m</AppText>
          : <TextLink onPress={() => gps.run(getDeviceLocation, setReportLocation)}>{gps.busy ? 'Mencari…' : 'Gunakan GPS'}</TextLink>}
      </View>
      <TextLink onPress={() => navigation.navigate('PilihLokasi', { selection: 'report' })}>{reportLocation ? 'Ubah' : 'Pilih di peta'}</TextLink>
    </Card>
    <Feedback message={gps.message || errors.location} />

    <View style={layout.group}>
      <AppText variant="heading">Jenis kejadian</AppText>
      <View style={[layout.row, { gap: 8 }]}>{incidentTypes.map(item => {
        const selected = item.value === type;
        return <Pressable key={item.value} accessibilityRole="button" accessibilityState={{ selected }} onPress={() => setType(item.value)} style={{ flex: 1, minHeight: 64, borderRadius: 14, borderWidth: selected ? 2 : 1, borderColor: selected ? theme.colors.primary : theme.colors.border, backgroundColor: selected ? theme.colors.soft : theme.colors.surface, alignItems: 'center', justifyContent: 'center', gap: 4, padding: 6 }}>
          <TypeIcon type={item.value} size={30} />
          <AppText variant="tinyStrong" color={selected ? theme.colors.primary : theme.colors.text}>{item.label}</AppText>
        </Pressable>;
      })}</View>
    </View>

    <View style={layout.group}>
      <AppText variant="heading">Tingkat keparahan</AppText>
      <Chips options={severityLevels} value={severity} onChange={setSeverity} tone="warning" />
      <AppText variant="tiny" color={theme.colors.muted}>{severityHint}</AppText>
    </View>

    <View style={layout.group}>
      <View style={layout.between}><AppText variant="heading">Deskripsi</AppText><AppText variant="tiny" color={theme.colors.muted}>{description.length}/{DESCRIPTION_MAX}</AppText></View>
      <Field placeholder="Contoh: air setinggi mata kaki di lajur kiri, dekat halte Unikom." value={description} onChangeText={setDescription} multiline maxLength={DESCRIPTION_MAX} inputStyle={{ minHeight: 84, textAlignVertical: 'top' }} error={errors.description} />
    </View>

    <View style={layout.group}>
      <View style={layout.between}><AppText variant="heading">Foto</AppText><AppText variant="tiny" color={theme.colors.muted}>Opsional</AppText></View>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, borderRadius: 14, borderWidth: 1, borderStyle: 'dashed', borderColor: theme.colors.border, backgroundColor: theme.colors.surface, opacity: 0.7 }}>
        <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: theme.colors.background, alignItems: 'center', justifyContent: 'center' }}><Icon name="camera" size={20} color={theme.colors.muted} /></View>
        <View style={layout.flex}><AppText variant="label">Unggah foto belum tersedia</AppText><AppText variant="tiny" color={theme.colors.muted}>Foto (1 JPG, maks. 500 KB) menyusul setelah server mendukungnya. Laporan teks tetap tercatat penuh.</AppText></View>
      </View>
    </View>

    {signedIn && credibility.data && !certified && <Notice icon="award" title="Naikkan bobot laporan Anda" detail="Ikuti Sertifikasi Pelapor di LumiSeal" onPress={() => navigation.navigate('SertifikasiPelapor')} />}
    {signedIn && credibility.status === 'error' && <Notice tone="warning" icon="alert-circle" title="Kuota dan tingkat pelapor belum bisa dimuat" detail={credibility.error.message} onPress={credibility.reload} />}
  </Screen>;
}

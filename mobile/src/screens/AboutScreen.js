import { Linking, View } from 'react-native';
import { AppText, Card, Header, MenuRow, Screen, SectionHeading } from '../components/ui';
import Logo from '../components/Logo';
import { theme } from '../theme';
import app from '../../app.json';

const sources = [
  ['Rute dan pencarian tempat', 'openrouteservice, data OpenStreetMap', 'https://openrouteservice.org'],
  ['Cuaca', 'Open-Meteo', 'https://open-meteo.com'],
  ['Laporan banjir', 'PetaBencana.id', 'https://petabencana.id'],
];

export default function AboutScreen({ navigation }) {
  const version = app.expo.version;
  return <Screen>
    <Header navigation={navigation} title="Tentang RUAS" />
    <View style={{ alignItems: 'center', gap: 8, paddingVertical: 12 }}>
      <Logo size={64} />
      <AppText variant="heading" color={theme.colors.dark}>RUAS</AppText>
      <AppText variant="caption" color={theme.colors.muted}>Versi {version}</AppText>
    </View>
    <Card>
      <AppText variant="body">RUAS membandingkan rute berdasarkan laporan warga, cuaca, dan data banjir, supaya Anda bisa memilih jalan yang lebih aman.</AppText>
      <AppText variant="caption" color={theme.colors.muted}>Tingkat risiko adalah perkiraan dari data yang ada, bukan jaminan keselamatan.</AppText>
    </Card>
    <SectionHeading>Sumber data</SectionHeading>
    <Card style={{ paddingVertical: 4, gap: 0 }}>
      {sources.map(([title, description, url], index) => <MenuRow key={title} icon="external-link" title={title} description={description} onPress={() => Linking.openURL(url)} last={index === sources.length - 1} />)}
    </Card>
  </Screen>;
}

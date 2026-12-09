import { DefaultTheme, NavigationContainer } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import HomeScreen from '../screens/HomeScreen';
import MapScreen from '../screens/MapScreen';
import ReportFormScreen from '../screens/ReportFormScreen';
import SavedRoutesScreen from '../screens/SavedRoutesScreen';
import ProfileScreen from '../screens/ProfileScreen';
import RouteRecommendationScreen from '../screens/RouteRecommendationScreen';
import IncidentDetailScreen from '../screens/IncidentDetailScreen';
import LoginScreen from '../screens/LoginScreen';
import RegisterScreen from '../screens/RegisterScreen';
import CertificationScreen from '../screens/CertificationScreen';
import TrainTrackerLinkScreen from '../screens/TrainTrackerLinkScreen';
import RunScheduleScreen from '../screens/RunScheduleScreen';
import PlansScreen from '../screens/PlansScreen';
import PaymentScreen from '../screens/PaymentScreen';
import ModerationQueueScreen from '../screens/ModerationQueueScreen';
import IncidentModerationScreen from '../screens/IncidentModerationScreen';
import ApiKeysScreen from '../screens/ApiKeysScreen';
import ChangePasswordScreen from '../screens/ChangePasswordScreen';
import AlertsScreen from '../screens/AlertsScreen';
import ReportHistoryScreen from '../screens/ReportHistoryScreen';
import AboutScreen from '../screens/AboutScreen';
import BottomTabBar from './BottomTabBar';
import { useAppContext } from '../hooks/useAppContext';
import { theme } from '../theme';

const Stack = createNativeStackNavigator();
const Tab = createBottomTabNavigator();

function MainTabs() {
  return (
    <Tab.Navigator initialRouteName="Home" backBehavior="history" screenOptions={{ headerShown: false }} tabBar={props => <BottomTabBar {...props} />}>
      <Tab.Screen name="Home" component={HomeScreen} />
      <Tab.Screen name="Peta" component={MapScreen} />
      <Tab.Screen name="Lapor" component={ReportFormScreen} />
      <Tab.Screen name="RuteSaya" component={SavedRoutesScreen} options={{ title: 'Rute Saya' }} />
      <Tab.Screen name="Profil" component={ProfileScreen} />
    </Tab.Navigator>
  );
}

/**
 * Gerbang autentikasi: tanpa sesi dan bukan tamu, aplikasi dibuka di layar Login. Setelah masuk
 * (atau memilih lanjut tanpa akun) navigator berganti ke tab utama. Logout dan sesi kedaluwarsa
 * mengembalikan pengguna ke Login.
 */
export default function RootNavigator() {
  const { authState, signedIn, guest } = useAppContext();
  if (authState === 'restoring') return null; // tertutup animasi pembuka
  const inApp = signedIn || guest;
  return (
    <NavigationContainer theme={{ ...DefaultTheme, colors: { ...DefaultTheme.colors, primary: theme.colors.primary, background: theme.colors.background, card: theme.colors.surface, text: theme.colors.text, border: theme.colors.border } }}>
      <Stack.Navigator screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.colors.background } }}>
        {inApp ? <>
          <Stack.Screen name="MainTabs" component={MainTabs} options={{ animation: 'fade' }} />
          <Stack.Screen name="RekomendasiRute" component={RouteRecommendationScreen} />
          <Stack.Screen name="DetailKejadian" component={IncidentDetailScreen} />
          <Stack.Screen name="PilihLokasi" component={MapScreen} options={{ presentation: 'modal', gestureEnabled: true }} />
          <Stack.Screen name="SertifikasiPelapor" component={CertificationScreen} />
          <Stack.Screen name="TautkanTrainTracker" component={TrainTrackerLinkScreen} />
          <Stack.Screen name="DetailJadwalLari" component={RunScheduleScreen} />
          <Stack.Screen name="PaketPlus" component={PlansScreen} />
          <Stack.Screen name="PembayaranQris" component={PaymentScreen} />
          <Stack.Screen name="AntreanModerasi" component={ModerationQueueScreen} />
          <Stack.Screen name="ModerasiKejadian" component={IncidentModerationScreen} />
          <Stack.Screen name="KelolaApiKey" component={ApiKeysScreen} />
          <Stack.Screen name="GantiPassword" component={ChangePasswordScreen} />
          <Stack.Screen name="Peringatan" component={AlertsScreen} />
          <Stack.Screen name="RiwayatLaporan" component={ReportHistoryScreen} />
          <Stack.Screen name="TentangRuas" component={AboutScreen} />
        </> : null}
        {/* Login dan Registrasi ada di kedua kondisi. Tanpa navigationKey yang berganti, React Navigation
            mempertahankan route Login saat gerbang terbuka, sehingga pengguna tertahan di Login setelah
            berhasil masuk. Kunci baru membuang route itu dan stack mulai dari layar pertama (MainTabs). */}
        <Stack.Group navigationKey={inApp ? 'app' : 'auth'}>
          {/* Saat gerbang berganti (masuk, keluar, sesi kedaluwarsa) MainTabs atau Login memudar masuk,
              bukan didorong dari samping. Tamu yang membuka Login dari dalam aplikasi tetap memakai animasi bawaan. */}
          <Stack.Screen name="Login" component={LoginScreen} options={inApp ? undefined : { animation: 'fade' }} />
          <Stack.Screen name="Registrasi" component={RegisterScreen} />
        </Stack.Group>
      </Stack.Navigator>
    </NavigationContainer>
  );
}

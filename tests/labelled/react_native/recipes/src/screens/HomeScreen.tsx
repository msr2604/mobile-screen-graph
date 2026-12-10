import { Button, FlatList, View } from 'react-native';
import { openSettings } from '../helpers';

export function HomeScreen({ navigation }) {
  const recent: string[] = [];
  recent.push('Profile');
  return (
    <View>
      <FlatList data={recent} renderItem={({ item }) => (
        <Button title={item} onPress={() => navigation.navigate('Recipe', { id: item })} />
      )} />
      <Button title="Search" onPress={() => navigation.push('Search')} />
      <Button title="Settings" onPress={() => openSettings(navigation)} />
    </View>
  );
}

import streamlit as st
import requests
from PIL import Image
from io import BytesIO
import pandas as pd
from google import genai
from geopy.distance import great_circle # 距離計算
import random
import googlemaps
import os
import pydeck as pdk
import time 
import streamlit.components.v1 as components
import base64
import json # JSONデータを扱うために
from streamlit_geolocation import streamlit_geolocation

# --- 🚨 修正1: アプリ全体の背景色をファイルの先頭に追加 🚨
st.markdown("""
<style>
/* アプリ全体の背景色を淡いベージュ (#FFFBF0) に設定 */
.main {
            background-color: #FFFBF0; 
}
.stSidebar {
            background-color: #F8F8FF; 
}
[data-testid="stHeader"] {
            background-color: #FFFBF0; 
}
/* ---------------------------------------------------- */

/* 🚨 修正2: 各スポット行の背景色を定義 🚨 */
.spot-list-container {
            background-color: transparent; 
            padding: 10px;
            border-radius: 5px;
             margin-top: 10px; 
}
.spot-list-title {
            font-size: 1.5em;
            font-weight: bold;
            padding-bottom: 5px;
            margin-bottom: 5px;
            border-bottom: 2px solid #EEEEEE;
}
.spot-label-div {
            background-color:
            font-weight: bold;
            font-size: 1.2em;
            width: 100%;
            text-align: center;
            padding: 8px 0;
            border-radius: 5px 0 0 5px;
            height: 100%;
            display: flex;
            align-items: center;
            justify-content: center;
}
.spot-adjectives-div {
            background-color:
            flex-grow: 1;
            padding: 8px 10px;
            border-radius: 0 5px 5px 0;
            height: 100%;
            display: flex;
            align-items: center;
            white-space: nowrap;
            overflow: hidden;
}
/* Streamlitのボタンの親要素の余白を調整 */
[data-testid^="stHorizontalBlock"] > div:nth-child(3) {
            display: flex;
            align-items: center;
            height: 100%;
}
</style>
""", unsafe_allow_html=True)
# ----------------------------------------------------

# --- Google Maps APIキーを設定 ---
API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "AIzaSyDreCzBroIiwfSnraoJid5upeCnJxLs7TA")
gmaps = googlemaps.Client(key=API_KEY)


# Gemini APIクライアントの初期化
try:
    client = genai.Client()
except Exception:
    st.error("❌ Gemini APIクライアントの初期化に失敗しました。APIキーを確認してください。")
    client = None

# 画像言語化のためのプロンプト (変更なし)
CUSTOM_PROMPT = (
    "写真に当てはまると思う旅行者が興味を引くような形容詞を最大3つまで出力してください．"
    "形容詞のみをカンマ区切りで出力してください。"
)

# 🚨 新しい言語化のためのプロンプト 🚨 (変更なし)
CATCHCOPY_PROMPT = (
    "あなたは旅行写真の雰囲気を短く表現するライターです．"
    "これから写真を見て，この写真の雰囲気や体験を表現してください．"
    "場所や観光地の固有名詞を直接挙げる必要はありませんが，その土地ならではの空気感や風物詩，五感で感じられる瞬間を一文で表してください．"
    "出力は日本語，短い一文（15 文字～30 文字程度）"
    "例：「歴史を感じる石畳に響く下駄の音」，「蒸し暑さを溶かすふわふわのかき氷」，「活気あふれる市場で味わう、獲れたての海の幸」．"
    "写真を見て感じた体験を一文で答えてください."
)
# ------------------------------------

# 🚨 エリアとファイル名の紐付け設定 🚨 (変更なし)
AREA_CONFIG = {
    '富田エリア': {
        'file_name': '富田駅.xlsx',
        'center_lat': 34.82989815,
        'center_lon': 135.5933972
        },
        
    '高槻エリア': {
        'file_name': '高槻駅.xlsx',
        'center_lat': 34.85160594, 
        'center_lon': 135.61766932
        }
    
}

# --- ユーティリティ関数 (変更なし) ---
def geocode_location(location_name):
    # GPS利用のため、この関数は直接は使いませんが、互換性のため残します
    # ... (既存のコードと同じ) ...
    try:
        results = gmaps.geocode(location_name, language='ja')
        if results:
            result = results[0]
            lat = result['geometry']['location']['lat']
            lng = result['geometry']['location']['lng']
            formatted_address = result['formatted_address']

            return {
                "location_name": location_name,
                "latitude": lat,
                "longitude": lng,
                "formatted_address": formatted_address
            }
        else:
            return None
    except Exception:
        return None


def download_image(url):
    # ... (既存のコードと同じ) ...
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status() 
        image = Image.open(BytesIO(response.content))
        return image
    except requests.exceptions.RequestException:
        return None
    except Exception:
        return None

def load_spot_data(file_name):
    # ... (既存のコードと同じ) ...
    LAT_COLS = ['latitude', 'lat']
    LON_COLS = ['longitude', 'lon']
    
    try:
        file_path = os.path.join(os.getcwd(), file_name)
        if not os.path.exists(file_path):
             file_path = file_name 
             if not os.path.exists(file_path):
                 st.error(f"❌ エラー: ファイル '{file_name}' が見つかりません。")
                 return None

        df = pd.read_excel(file_path) 
        df.columns = df.columns.str.strip()
        
        found_lat_col = next((col for col in df.columns if col.lower() in [c.lower() for c in LAT_COLS]), None)
        found_lon_col = next((col for col in df.columns if col.lower() in [c.lower() for c in LON_COLS]), None)

        if 'Name' not in df.columns or 'pic_1' not in df.columns or not found_lat_col or not found_lon_col:
            st.error(f"❌ エラー: ファイル '{file_name}' に必要な列（'Name', 'pic_1', 'latitude'/'longitude'など）が見つかりません。")
            return None
        
        # 内部で使う標準名 ('lat', 'lon') にリネーム
        df = df.rename(columns={
            found_lat_col: 'lat',
            found_lon_col: 'lon'
        })
        
        df = df.dropna(subset=['lat', 'lon']).copy()
        
        df_unique_locations = df.drop_duplicates(subset=['lat', 'lon'], keep='first')

        if len(df_unique_locations) > 4:
            df_spots = df_unique_locations.head(4).copy()
        else:
            df_spots = df_unique_locations.copy()
            
        return df_spots[['Name', 'pic_1', 'lat', 'lon']]
    
    except Exception as e:
        st.error(f"❌ エラー: ファイル '{file_name}' の読み込み中に予期せぬ問題が発生しました: {e}")
        return None


def find_nearest_area(user_lat, user_lon):
    # ... (既存のコードと同じ) ...
    """ユーザー座標から最も近いエリアを特定し、ファイル名を返す"""
    user_coords = (user_lat, user_lon)
    min_distance = float('inf')
    nearest_file = None
    nearest_area_name = None

    for area_name, config in AREA_CONFIG.items():
        area_coords = (config['center_lat'], config['center_lon'])
        distance = great_circle(user_coords, area_coords).km
        
        if distance < min_distance:
            min_distance = distance
            nearest_file = config['file_name']
            nearest_area_name = area_name
    
    return nearest_file, nearest_area_name, min_distance

# pydeck用の色の変換関数 (変更なし)
def color_to_rgb(color):
    r,g,b = color
    return[r,g,b,200]

# pydeck用のラベル生成関数 (変更なし)
def make_label(row):
    if row['color'] == (255,0,0):
        # スポットはラベル(A,B,C...)のみ表示
        return str(row['name']).split(':')[0]
    else:
        # 現在地
        return "現在地"
    

# --- 4. 状態管理のための初期設定 ---
if 'search_performed' not in st.session_state:
    st.session_state.search_performed = False
if 'user_location_data' not in st.session_state:
    st.session_state.user_location_data = None
if 'spot_results' not in st.session_state:
    st.session_state.spot_results = None
if 'current_view' not in st.session_state:
    st.session_state.current_view = 'main'
if 'selected_spot_label' not in st.session_state:
    st.session_state.selected_spot_label = None
if 'gps_data' not in st.session_state:
    st.session_state.gps_data = None

# 🚨 修正 A: GPS取得の状態管理 🚨
if 'gps_data' not in st.session_state:
    st.session_state.gps_data = None # {'lat': float, 'lon': float} または {'error': str}


# --- 詳細画面からメイン画面に戻るための関数 (変更なし) ---
def reset_view():
    st.session_state.current_view = 'main'
    st.session_state.selected_spot_label = None
    st.rerun() # 画面を再描画

# --- スポットの選択と詳細画面への遷移関数 (変更なし) ---
def select_spot(label):
    st.session_state.selected_spot_label = label
    st.session_state.current_view = 'detail'
    st.rerun() # 画面を再描画

# --- 検索処理の本体 (GPS座標を受け取るように変更) ---
def run_search(user_lat, user_lon):
    if not client: return
    
    st.session_state.current_view = 'main'
    st.session_state.selected_spot_label = None

    # ユーザーの位置情報を保存
    st.session_state.user_location_data = {
        "location_name": "現在地",
        "latitude": user_lat,
        "longitude": user_lon,
        "formatted_address": f"緯度: {user_lat}, 経度: {user_lon} (ブラウザGPS)"
    }

    # --- B. 最も近いエリアのExcelファイルを自動選択 ---
    with st.spinner(f"現在地（緯度: {user_lat}, 経度: {user_lon}）から最寄りの分析エリアを特定中..."):
        file_to_load, area_name, distance = find_nearest_area(user_lat, user_lon)
    
    # スポットデータの読み込み
    df_spots = load_spot_data(file_to_load)
    if df_spots is None: 
        st.session_state.search_performed = True
        return 

    # 識別子（A, B, C...）を付与
    labels = ['A', 'B', 'C', 'D']
    df_spots['label'] = labels[:len(df_spots)]

    st.info(f"✅ 現在地を特定しました。分析エリア: **{area_name}** (中心点まで {distance:.1f} km)")
    st.subheader("🧠 スポット分析中...")
    
    results_list = []
    progress_bar = st.progress(0)
    total_spots = len(df_spots)
    
    if total_spots == 0:
        st.warning("⚠️ 分析対象のユニークなスポットが見つかりませんでした。")
        progress_bar.empty()
        st.session_state.search_performed = True
        return 

    # --- D. スポットデータの分析ループ (形容詞と言語化) ---
    for index, row in df_spots.iterrows():
        spot_name = row['Name']
        pic_url = row['pic_1']
        
        # 1. 画像URLから画像をダウンロード
        image = download_image(pic_url)
        
        adjectives = "" 
        
        if image is None:
            adjectives = 'エラー (画像ダウンロードまたは処理失敗)'
        else:
            # 2. Gemini APIへの入力データを作成・呼び出し
            contents = [CUSTOM_PROMPT, image] 
            try:
                response = client.models.generate_content(model="gemini-2.5-flash", contents=contents)
                generated_adjectives = response.text.strip()
                adjectives_list = [adj.strip() for adj in generated_adjectives.split(',') if adj.strip()]
                adjectives = ', '.join(adjectives_list)
            except Exception as e:
                adjectives = f'エラー (エラー: {e})'
        
        # 結果をリストに追加
        results_list.append({
            'label': row['label'],
            'Name': spot_name,
            'pic_1': pic_url,
            'adjectives': adjectives,
            'lat': row['lat'],
            'lon': row['lon'],
            'image_data': image
        })
        
        # プログレスバーを更新
        current_progress = min((index + 1) / total_spots, 1.0)
        progress_bar.progress(current_progress)
    
    progress_bar.empty()
    st.success("✅ 分析完了")
    
    # 検索結果をセッションステートに保存
    st.session_state.spot_results = results_list
    st.session_state.search_performed = True
    
# ---------------------------------------------------------


# --- 5. Streamlit UIとメインロジック ---

st.title("🗺️ DOIDOI")
st.caption("周辺の魅力的なスポット紹介")

st.markdown("ボタンを押すと、**ブラウザのGPS機能**を使って現在地を特定し、周辺スポットの分析を開始します。")

# 🚨 GPS検索ボタンのロジック (変更なし)
if st.button("📍 現在地から検索する", key="gps_search_button"):
    st.session_state.search_performed = False 
    st.session_state.gps_data = 'pending' # 取得中であることを示す状態を設定
    st.rerun() 

# streamlit-geolocation の組み込み (変更なし)
geolocation = streamlit_geolocation()

# ... (Geolocationの結果を処理するロジック - 変更なし) ...

# --- 💡 GPS取得失敗時のフォールバック処理 (手動入力の修正) 💡
# まだ検索が行われていない場合、またはGPS取得が保留中の場合に表示
if not st.session_state.search_performed or st.session_state.gps_data == 'pending': 
    with st.expander("位置情報が取得できない場合（手動入力）", expanded=False):
        st.warning("💡 位置情報が取得できない場合、またはデバッグ用として座標を手動入力してください。")
        
        # 初期値として高槻駅周辺の座標を使用
        manual_lat = st.number_input("緯度 (Lat)", value=34.851605, format="%.6f", key="manual_lat")
        manual_lon = st.number_input("経度 (Lon)", value=135.617669, format="%.6f", key="manual_lon")
        
        # 🚨 ここを修正: 手動検索ボタンが押されたときの動作を定義 🚨
        if st.button("▶️ 手動座標で検索実行", key="manual_run_button"):
            # 検索フラグをリセットし、手動座標をGPSデータとして保存
            st.session_state.search_performed = False
            st.session_state.gps_data = {'lat': manual_lat, 'lon': manual_lon}
            
            # 手動入力で検索を実行
            st.info(f"✅ 手動座標で検索を実行します: 緯度 {manual_lat}, 経度 {manual_lon}")
            run_search(manual_lat, manual_lon)
            st.rerun() # 検索結果を表示するために再実行
            
# --- 🚨 GPSデータ取得後の処理 (変更なし) 🚨
if st.session_state.gps_data and st.session_state.gps_data != 'pending' and not st.session_state.search_performed:
    gps_data = st.session_state.gps_data
    
    # 成功した場合の検索実行
    if gps_data['lat'] is not None and gps_data['lon'] is not None:
        run_search(gps_data['lat'], gps_data['lon'])

# --- 6. メイン表示ロジック (検索結果がある場合のみ) ---
# ... (以降のロジックは変更なし)
if st.session_state.search_performed and st.session_state.user_location_data and st.session_state.spot_results:

    # ... (pydeck用のデータ準備ロジック)
    
    # 📍 pydeck用地図データの準備
    user_df = pd.DataFrame({
        'name': [st.session_state.user_location_data['location_name'] + ' (現在地/検索地点)'],
        'lat': [st.session_state.user_location_data['latitude']],
        'lon': [st.session_state.user_location_data['longitude']],
        'color': [(0, 0, 255)], # 青色
        'size': [600],
        'text': ["現在地"]
    })

    spot_map_data = pd.DataFrame(st.session_state.spot_results)
    spot_map_data['color'] = [(255, 0, 0) for _ in range(len(spot_map_data))] # 赤色
    spot_map_data['size'] = 400
    spot_map_data['name'] = spot_map_data['label'] + ': ' + spot_map_data['Name']
    spot_map_data['text'] = spot_map_data['label']
    
    spot_map_df_final = spot_map_data[['name', 'lat', 'lon', 'color', 'size', 'text']]
    combined_map_df = pd.concat([user_df, spot_map_df_final], ignore_index=True)
    combined_map_df['rgba'] = combined_map_df['color'].apply(color_to_rgb)


    if st.session_state.current_view == 'detail':
        selected_label = st.session_state.selected_spot_label
        selected_spot = next((s for s in st.session_state.spot_results if s['label'] == selected_label), None)
        if selected_spot:
            st.button("↩️ メイン画面に戻る", on_click=reset_view, key="back_button")
            image_data = selected_spot.get('image_data')
            catchcopy_text = "キャッチコピー生成中..."
            
            if image_data:
                with st.spinner("✨ 出力中..."):
                    contents = [CATCHCOPY_PROMPT, image_data]
                    try:
                        response = client.models.generate_content(model="gemini-2.5-flash", contents=contents)
                        catchcopy_text = response.text.strip()
                    except Exception as e:
                        catchcopy_text = f'キャッチコピー生成エラー: {e}'
            else:
                catchcopy_text = '画像データがないため、キャッチコピーを生成できません。'


            st.markdown(f"""
            <div style='background-color: #F8F4E8; padding: 20px; border-radius: 10px; margin-bottom: 20px; text-align: center;'>
                <p style='font-size: 1.1em; line-height: 1.6; font-weight: bold;'>{catchcopy_text}</p>
            </div>
            """, unsafe_allow_html=True)
            col_img, col_space = st.columns([2, 1]) 
 
            with col_img:
                if image_data:
                    st.image(image_data, caption="", use_container_width=True)
                else:
                    st.error("画像データが見つかりませんでした。")
                
        else:
            st.error("選択されたスポット情報が見つかりません。")
            reset_view()
 
        st.stop() 

 
    else: 
        st.subheader("🗺️ 周辺スポット分析結果")
        
        view_state = pdk.ViewState(
            latitude=st.session_state.user_location_data['latitude'],
            longitude=st.session_state.user_location_data['longitude'],
            zoom=13,
            )
        
        point_layer = pdk.Layer(
            "ScatterplotLayer",
            data=combined_map_df,
            get_position='[lon, lat]',
            get_color='rgba',
            get_radius='size',
            pickable=True,
)

        text_layer = pdk.Layer(
            "TextLayer",
            data=combined_map_df,
            get_position='[lon, lat]',
            get_text='text',
            get_size='24',
            get_color='[0, 0, 0, 255]', # 黒文字
            get_alignment_baseline="'bottom'",
        )

        r = pdk.Deck(
            layers=[point_layer, text_layer],
            initial_view_state=view_state,
            map_style='mapbox://styles/mapbox/light-v10'
            )
        
        
        st.pydeck_chart(r)
        st.markdown("---")
        st.subheader("💡 スポットの雰囲気")
        
        # --- スポット結果のリスト表示 ---
        for spot in st.session_state.spot_results:
            col_label, col_img, col_info, col_btn = st.columns([0.5, 1.5, 3, 1.5])
            
            # ラベル (A, B, C...)
            with col_label:
                 st.markdown(f"""
                 <div class='spot-label-div' style='background-color: #FFD700; color: #333; height: 100%;'>
                    {spot['label']}
                 </div>
                 """, unsafe_allow_html=True)

            # 画像
            with col_img:
                image_data = spot.get('image_data')
                if image_data:
                    st.image(image_data, caption="", use_container_width=True)
                else:
                    st.warning("No Image")

            # スポット名と形容詞 ★★★ ここに形容詞が表示されます ★★★
            with col_info:
                st.markdown(f"**{spot['Name']}**")
                # 💡 デバッグとして、形容詞を目立つように表示
                st.markdown(f"""
                <div style='background-color: #F0F8FF; padding: 5px; border-radius: 5px;'>
                    **雰囲気:** {spot['adjectives']}
                </div>
                """, unsafe_allow_html=True)
                
            # 詳細ボタン
            with col_btn:
                # CSSで中央寄せを試みるためのダミー要素
                st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
                st.button(f"詳細へ ({spot['label']})", on_click=select_spot, args=(spot['label'],), key=f"select_{spot['label']}")


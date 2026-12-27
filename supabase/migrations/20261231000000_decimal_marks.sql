cd /workspaces/edumateclasssesv18tredy/tuition_app
python -c "import PIL" 2>/dev/null || pip install -q pillow
python - <<'EOF'
from PIL import Image
p = "assets/icon.png"
img = Image.open(p).convert("RGBA")
if img.width != img.height:
    side = max(img.width, img.height)
    bg = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    bg.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    img = bg
if img.width != 512:
    img = img.resize((512, 512), getattr(Image, "Resampling", Image).LANCZOS)
img.save(p, format="PNG")
print("Icon ready:", img.mode, img.size)
EOF

rm -rf build
if [ -z "$FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD" ]; then
  read -s -p "Keystore password: " PW; echo
  export FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD="$PW" FLET_ANDROID_SIGNING_KEY_PASSWORD="$PW"
fi

flet build apk --build-number 3 --build-version 2.1.0 \
  --android-signing-key-store ~/d2-release.jks \
  --android-signing-key-alias d2 && \
mv build/apk/app-release.apk "build/apk/D2 Learning Hub.apk"-- Decimal marks (e.g. 2.5). Run AFTER 20261230000000_test_attempt_answers.sql
begin;
alter table test_sets alter column total_marks type numeric(6,2);
alter table test_questions alter column marks type numeric(6,2);
alter table test_attempt_answers alter column marks type numeric(6,2);
alter table test_attempt_answers alter column earned type numeric(6,2);
alter table scores alter column score type numeric(6,2);
alter table scores alter column total type numeric(6,2);
commit;

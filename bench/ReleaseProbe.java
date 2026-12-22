package com.movies47.benchmark;
import android.app.*;import android.app.usage.*;import android.content.*;import android.database.*;import android.database.sqlite.*;import android.os.*;import android.security.keystore.*;import android.os.storage.StorageManager;import android.util.Base64;import org.json.*;import java.io.*;import java.security.*;import javax.crypto.*;import java.nio.charset.StandardCharsets;
/** Synthetic fixtures only; refuses to run on physical devices. No network permission. */
public final class ReleaseProbe extends Instrumentation {
 public void onCreate(Bundle args){super.onCreate(args);new Thread(()->{Bundle result=new Bundle();try{
  String hardware=Build.HARDWARE.toLowerCase(java.util.Locale.ROOT),fingerprint=Build.FINGERPRINT.toLowerCase(java.util.Locale.ROOT);
  if(!"true".equals(args.getString("synthetic"))||!(hardware.contains("ranchu")||hardware.contains("goldfish"))||!(fingerprint.contains("generic")||fingerprint.contains("sdk")||fingerprint.contains("emu64")))throw new IllegalStateException("Disposable synthetic emulator required");
  Context c=getTargetContext();JSONObject out=new JSONObject().put("synthetic",true).put("sdk",Build.VERSION.SDK_INT).put("hardware",Build.HARDWARE).put("operation",args.getString("operation","storage"));
  if("seed".equals(args.getString("operation")))seed(c,args,out);
  if("smoke".equals(args.getString("operation")))smoke(c,args,out);
  if("upgradeSeed".equals(args.getString("operation"))){seed(c,args,out);upgradeSeed(c);}
  if(args.getString("operation","").startsWith("upgrade"))out.put("preservedState",upgradeSnapshot(c));
  storage(c,out);File dest=new File(c.getExternalFilesDir(null),"release-benchmark.json");try(FileOutputStream f=new FileOutputStream(dest)){f.write(out.toString(2).getBytes(StandardCharsets.UTF_8));}result.putString("resultFile",dest.getAbsolutePath());finish(Activity.RESULT_OK,result);
 }catch(Throwable e){result.putString("error",e.getClass().getSimpleName()+": "+e.getMessage());finish(Activity.RESULT_CANCELED,result);}},"release-fixture").start();}
 private static void put(SQLiteDatabase db,String k,String v){ContentValues row=new ContentValues();row.put("k",k);row.put("v",v);db.insertWithOnConflict("meta",null,row,SQLiteDatabase.CONFLICT_REPLACE);}
 private static String seal(String text)throws Exception {KeyStore store=KeyStore.getInstance("AndroidKeyStore");store.load(null);String alias="movies47.config";if(!store.containsAlias(alias)){KeyGenerator generator=KeyGenerator.getInstance("AES","AndroidKeyStore");generator.init(new KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());generator.generateKey();}Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,(javax.crypto.SecretKey)store.getKey(alias,null));byte[] body=cipher.doFinal(text.getBytes(StandardCharsets.UTF_8)),iv=cipher.getIV(),all=new byte[iv.length+body.length];System.arraycopy(iv,0,all,0,iv.length);System.arraycopy(body,0,all,iv.length,body.length);return Base64.encodeToString(all,Base64.NO_WRAP);}
 private static void seed(Context c,Bundle args,JSONObject out)throws Exception {
  File file=c.getDatabasePath("movies47.db");if(!file.isFile())throw new IllegalStateException("Launch the installed release to create its own database before seeding");
  JSONObject config=new JSONObject().put("id","synthetic-benchmark").put("type","xtream").put("name","Synthetic local benchmark").put("url","http://127.0.0.1:8787/benchmark").put("username","test").put("password","test").put("revision",1);
  String source=Base64.encodeToString(MessageDigest.getInstance("SHA-256").digest(("xtream\nhttp://127.0.0.1:8787/benchmark\ntest\ntest").getBytes(StandardCharsets.UTF_8)),Base64.NO_WRAP);
  SQLiteDatabase db=SQLiteDatabase.openDatabase(file.getAbsolutePath(),null,SQLiteDatabase.OPEN_READWRITE);int count=Integer.parseInt(args.getString("rows","270000"));if(count<1000||count>300000)throw new IllegalArgumentException("Fixture row limit");
  long started=SystemClock.elapsedRealtime();db.beginTransaction();try{
   db.delete("items",null,null);try(SQLiteStatement row=db.compileStatement("INSERT INTO items(id,kind,name,category,art,url,ext,sort_order,rating,added) VALUES(?,?,?,?,?,?,?,?,?,?)")){
    for(int n=0;n<count;n++){String kind=n<count*12/100?"live":n<count*86/100?"movie":"series";row.bindString(1,"bench-"+n);row.bindString(2,kind);row.bindString(3,"Benchmark "+kind+" "+String.format(java.util.Locale.ROOT,"%06d",n));row.bindString(4,"Category "+(n%400));row.bindString(5,"http://127.0.0.1:8787/poster/"+(n%256)+".jpg");row.bindString(6,"");row.bindString(7,"mp4");row.bindLong(8,n);row.bindDouble(9,n%10);row.bindLong(10,1700000000+n);row.executeInsert();}
   }
   put(db,"source",source);put(db,"config",seal(config.toString()));put(db,"revision","1");for(String kind:new String[]{"live","movie","series"})put(db,"sync_"+kind,String.valueOf(System.currentTimeMillis()));
   db.setTransactionSuccessful();
  }finally{db.endTransaction();}try(Cursor checkpoint=db.rawQuery("PRAGMA wal_checkpoint(TRUNCATE)",null)){checkpoint.moveToFirst();}db.close();
  c.getSharedPreferences("private",0).edit().putString("token",seal("synthetic-benchmark-only")).putString("assignments",seal(new JSONObject().put("revision",1).put("playlists",new JSONArray().put(config)).toString())).commit();
  c.getSharedPreferences("settings",0).edit().putBoolean("panel_authorized",true).putBoolean("blocked",false).putBoolean("auto_app_updates",false).putBoolean("autoplay",false).putBoolean("profile_chooser",false).putBoolean("profile_setup_seen",true).putString("app_language","en").putString("last_section","live").putString("tv_section","live").putString("mobile_mode","standard").putString("tv_mode","standard").putString("library_rotation","auto").commit();
  c.getSharedPreferences("data_consent",0).edit().putInt("notice_version",1).putBoolean("diagnostics",false).putLong("accepted_at",System.currentTimeMillis()).commit();
  c.getSharedPreferences("device_setup",0).edit().putBoolean("complete",true).commit();
  out.put("rows",count).put("fixtureSeedMs",SystemClock.elapsedRealtime()-started).put("fixtureNoticeAcknowledgedLocally",true).put("diagnostics",false);
 }
 private static void upgradeSeed(Context c)throws Exception {
  c.getSharedPreferences("settings",0).edit().putString("installation_id","00000000-0000-4000-8000-000000000018").putString("pair_code","TEST5").commit();
  try(SQLiteDatabase db=SQLiteDatabase.openDatabase(c.getDatabasePath("movies47.db").getPath(),null,SQLiteDatabase.OPEN_READWRITE)){
   db.execSQL("INSERT OR REPLACE INTO viewer_profiles(id,name,avatar,salt,hash,prefs,created) VALUES('upgrade-protected','Synthetic protected profile','orbit','synthetic-salt-marker','synthetic-hash-marker','{\"app_language\":\"fr\",\"autoplay\":false}',1)");
   db.execSQL("INSERT OR REPLACE INTO viewer_state(profile,source,kind,id,favorite,position,last_played) SELECT a.v,s.v,'movie','bench-200',1,12345,1700000000000 FROM meta a,meta s WHERE a.k='active_profile' AND s.k='source'");
   db.execSQL("INSERT OR REPLACE INTO viewer_visibility(profile,source,kind,type,value) SELECT a.v,s.v,'movie','item','bench-201' FROM meta a,meta s WHERE a.k='active_profile' AND s.k='source'");
  }
 }
 private static JSONObject upgradeSnapshot(Context c)throws Exception {
  JSONObject result=new JSONObject();android.content.SharedPreferences settings=c.getSharedPreferences("settings",0),secrets=c.getSharedPreferences("private",0);
  for(String key:new String[]{"installation_id","pair_code"})result.put(key,settings.getString(key,""));
  for(String key:new String[]{"token","assignments"})result.put(key,secrets.getString(key,""));
  try(SQLiteDatabase db=SQLiteDatabase.openDatabase(c.getDatabasePath("movies47.db").getPath(),null,SQLiteDatabase.OPEN_READONLY)){
   for(String sql:new String[]{"SELECT k,v FROM meta WHERE k IN ('source','config','active_profile','revision') ORDER BY k","SELECT id,name,avatar,salt,hash,prefs,created FROM viewer_profiles ORDER BY id","SELECT * FROM viewer_state ORDER BY profile,source,kind,id","SELECT * FROM viewer_visibility ORDER BY profile,source,kind,type,value","SELECT COUNT(*) FROM items"}){
    JSONArray rows=new JSONArray();try(Cursor cursor=db.rawQuery(sql,null)){while(cursor.moveToNext()){JSONArray row=new JSONArray();for(int n=0;n<cursor.getColumnCount();n++)row.put(cursor.isNull(n)?JSONObject.NULL:cursor.getString(n));rows.put(row);}}result.put(sql,rows);
   }
  }
  return result;
 }
 private static void storage(Context c,JSONObject out)throws Exception {
  JSONObject bytes=new JSONObject();if(Build.VERSION.SDK_INT>=26)StorageApi26.read(c,bytes);else bytes.put("method","API23 StorageStats unavailable; runner must provide allocated-directory measurements");out.put("storage",bytes);
  try(SQLiteDatabase db=SQLiteDatabase.openDatabase(c.getDatabasePath("movies47.db").getPath(),null,SQLiteDatabase.OPEN_READONLY)){
   JSONObject pages=new JSONObject();for(String name:new String[]{"page_count","page_size","freelist_count","auto_vacuum"})try(Cursor cursor=db.rawQuery("PRAGMA "+name,null)){cursor.moveToFirst();pages.put(name,cursor.getLong(0));}out.put("databasePages",pages);
  }
 }
 private void smoke(Context c,Bundle args,JSONObject out)throws Exception {
  String fixture=args.getString("fixture","");if(!java.util.Arrays.asList("aac","eac3","eightk","hevc4k").contains(fixture))throw new IllegalArgumentException("Synthetic fixture required");
  if(fixture.equals("hevc4k")&&Build.VERSION.SDK_INT!=23)throw new IllegalArgumentException("Android 6 emulator format-limit regression only");
  long resume=fixture.equals("hevc4k")?0:5000;
  try(SQLiteDatabase db=SQLiteDatabase.openDatabase(c.getDatabasePath("movies47.db").getPath(),null,SQLiteDatabase.OPEN_READWRITE)){
   ContentValues row=new ContentValues();row.put("id","signed-smoke");row.put("kind","movie");row.put("name","Synthetic signed release playback");row.put("category","Synthetic tests");row.put("art","");row.put("url","http://127.0.0.1:8787/media/"+fixture+".mp4");row.put("ext","mp4");row.put("position",resume);db.insertWithOnConflict("items",null,row,SQLiteDatabase.CONFLICT_REPLACE);
   try(Cursor profiles=db.rawQuery("SELECT name FROM sqlite_master WHERE name='viewer_state'",null)){if(profiles.moveToFirst())db.execSQL("INSERT OR REPLACE INTO viewer_state(profile,source,kind,id,position) SELECT a.v,s.v,'movie','signed-smoke',? FROM meta a,meta s WHERE a.k='active_profile' AND s.k='source'",new Object[]{resume});}
  }
  c.getSharedPreferences("settings",0).edit().putString("decoder","auto").putString("surface","surface").putBoolean("incognito",false).commit();
  Activity activity=startActivitySync(new Intent().setClassName(c.getPackageName(),c.getPackageName()+".PlayerActivity").putExtra("id","signed-smoke").putExtra("kind","movie").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
  try{
   if(fixture.equals("hevc4k")){
    String message="";long limit=SystemClock.elapsedRealtime()+90000;
    while(SystemClock.elapsedRealtime()<limit){message=screenText();if(message.contains("Video decoder failed. Open Playback")||message.contains("No compatible video track. Try Automatic quality"))break;Thread.sleep(200);}
    if(!message.contains("Video decoder failed. Open Playback")&&!message.contains("No compatible video track. Try Automatic quality"))throw new AssertionError("Android 6 emulator HEVC Main 10 limit remained unexplained: "+message);
    out.put("boundedFormatLimitExplained",true).put("syntheticFormatNotThroughputTest",true).put("message",message);
   }else if(fixture.equals("eightk")){
    String message="";long limit=SystemClock.elapsedRealtime()+20000;
    while(SystemClock.elapsedRealtime()<limit){message=screenText();if(message.contains("No compatible hardware decoder is available for this 8K stream"))break;Thread.sleep(200);}
    if(!message.contains("No compatible hardware decoder is available for this 8K stream"))throw new AssertionError("8K hardware limit was not explained: "+message);
    out.put("hardwareLimitExplained",true).put("synthetic8kIsNotHardwarePerformanceTest",true);
   }else{
    Thread.sleep(6500);clickLabel("Playback compatibility",activity);clickLabel("Playback information",activity);Thread.sleep(300);
    String text=screenText();java.util.regex.Matcher frames=java.util.regex.Pattern.compile("Visible frame output\\s+([0-9.]+) fps").matcher(text);if(!frames.find()||Double.parseDouble(frames.group(1))<=0)throw new AssertionError("No measured visible output in optimized release: "+text);
    if(fixture.equals("eac3")&&!text.matches("(?s).*Audio decoder: ffmpeg[^\\n]*eac3.*"))throw new AssertionError("Optimized EAC3 fixture did not select FFmpeg: "+text);
    if(text.contains("Audio format unsupported")||text.contains("decoder failed"))throw new AssertionError(text);
    out.put("visibleOutputFps",Double.parseDouble(frames.group(1))).put("playbackInformation",text).put("ffmpegEac3Confirmed",fixture.equals("eac3"));
   }
   android.graphics.Bitmap picture=getUiAutomation().takeScreenshot();if(picture!=null){try(FileOutputStream f=new FileOutputStream(new File(c.getExternalFilesDir(null),"release-smoke-"+fixture+".png"))){picture.compress(android.graphics.Bitmap.CompressFormat.PNG,100,f);}finally{picture.recycle();}}
  }finally{runOnMainSync(activity::finish);}
 }
 private static void text(android.view.accessibility.AccessibilityNodeInfo node,StringBuilder out){if(node==null)return;if(node.getText()!=null)out.append(node.getText()).append('\n');for(int n=0;n<node.getChildCount();n++)text(node.getChild(n),out);}
 private String screenText(){StringBuilder out=new StringBuilder();text(getUiAutomation().getRootInActiveWindow(),out);return out.toString();}
 private static android.view.accessibility.AccessibilityNodeInfo label(android.view.accessibility.AccessibilityNodeInfo node,String name){if(node==null)return null;if(name.contentEquals(node.getText()==null?"":node.getText())||name.contentEquals(node.getContentDescription()==null?"":node.getContentDescription()))return node;for(int n=0;n<node.getChildCount();n++){android.view.accessibility.AccessibilityNodeInfo child=label(node.getChild(n),name);if(child!=null)return child;}return null;}
 private static android.view.accessibility.AccessibilityNodeInfo scroll(android.view.accessibility.AccessibilityNodeInfo node){if(node==null)return null;if(node.isScrollable())return node;for(int n=0;n<node.getChildCount();n++){android.view.accessibility.AccessibilityNodeInfo found=scroll(node.getChild(n));if(found!=null)return found;}return null;}
 private void clickLabel(String name,Activity activity)throws Exception {
  for(int attempt=0;attempt<24;attempt++){
   android.view.accessibility.AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow(),found=label(root,name);
   if(found!=null){found.performAction(android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction.ACTION_SHOW_ON_SCREEN.getId());if(found.isVisibleToUser()){for(int n=0;found!=null&&n<5;n++,found=found.getParent())if(found.isClickable()&&found.performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK)){Thread.sleep(200);return;}}}
   android.view.accessibility.AccessibilityNodeInfo list=scroll(root);
   if(list!=null)list.performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_SCROLL_FORWARD);
   else if(name.equals("Playback compatibility")){
    android.graphics.Point size=new android.graphics.Point();activity.getWindowManager().getDefaultDisplay().getRealSize(size);long time=SystemClock.uptimeMillis();android.view.MotionEvent down=android.view.MotionEvent.obtain(time,time,0,size.x/2f,size.y/2f,0),up=android.view.MotionEvent.obtain(time,time+40,1,size.x/2f,size.y/2f,0);try{down.setSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);up.setSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);getUiAutomation().injectInputEvent(down,true);getUiAutomation().injectInputEvent(up,true);}finally{down.recycle();up.recycle();}
   }
   Thread.sleep(200);
  }
  throw new AssertionError("Control not available: "+name+"; "+screenText());
 }
 private static final class StorageApi26 {
  static void read(Context c,JSONObject bytes)throws Exception {StorageStats stats=((StorageStatsManager)c.getSystemService(Context.STORAGE_STATS_SERVICE)).queryStatsForPackage(StorageManager.UUID_DEFAULT,c.getPackageName(),android.os.Process.myUserHandle());bytes.put("method","Android StorageStats for this target UID").put("app",stats.getAppBytes()).put("dataIncludingCache",stats.getDataBytes()).put("cache",stats.getCacheBytes()).put("dataExcludingCache",Math.max(0,stats.getDataBytes()-stats.getCacheBytes()));}
 }

}

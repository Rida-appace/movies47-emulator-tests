package com.movies47.benchmark;
import android.app.*;import android.app.usage.*;import android.content.*;import android.database.*;import android.database.sqlite.*;import android.os.*;import android.security.keystore.*;import android.os.storage.StorageManager;import android.util.Base64;import org.json.*;import java.io.*;import java.security.*;import javax.crypto.*;import java.nio.charset.StandardCharsets;
/** Synthetic fixtures only; refuses to run on physical devices. No network permission. */
public final class ReleaseProbe extends Instrumentation {
 public void onCreate(Bundle args){super.onCreate(args);new Thread(()->{Bundle result=new Bundle();try{
  String hardware=Build.HARDWARE.toLowerCase(java.util.Locale.ROOT),fingerprint=Build.FINGERPRINT.toLowerCase(java.util.Locale.ROOT);
  if(!"true".equals(args.getString("synthetic"))||!(hardware.contains("ranchu")||hardware.contains("goldfish"))||!(fingerprint.contains("generic")||fingerprint.contains("sdk")||fingerprint.contains("emu64")))throw new IllegalStateException("Disposable synthetic emulator required");
  Context c=getTargetContext();JSONObject out=new JSONObject().put("synthetic",true).put("sdk",Build.VERSION.SDK_INT).put("hardware",Build.HARDWARE).put("operation",args.getString("operation","storage"));
  if("seed".equals(args.getString("operation")))seed(c,args,out);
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
 private static void storage(Context c,JSONObject out)throws Exception {
  JSONObject bytes=new JSONObject();if(Build.VERSION.SDK_INT>=26)StorageApi26.read(c,bytes);else bytes.put("method","API23 has no StorageStats; filesystem allocation is measured by the runner");out.put("storage",bytes);
 }
 private static final class StorageApi26 {
  static void read(Context c,JSONObject bytes)throws Exception {StorageStats stats=((StorageStatsManager)c.getSystemService(Context.STORAGE_STATS_SERVICE)).queryStatsForPackage(StorageManager.UUID_DEFAULT,c.getPackageName(),android.os.Process.myUserHandle());bytes.put("method","Android StorageStats for this target UID").put("app",stats.getAppBytes()).put("dataIncludingCache",stats.getDataBytes()).put("cache",stats.getCacheBytes()).put("dataExcludingCache",Math.max(0,stats.getDataBytes()-stats.getCacheBytes()));}
 }

}

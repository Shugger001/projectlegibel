#property strict
#property script_show_inputs

// Read calendar metadata only. Timestamps remain in broker server time.
void OnStart()
{
   datetime server_now=TimeTradeServer();
   if(server_now<=0)
   {
      Print("Legibel calendar probe failed: server time unavailable");
      return;
   }
   string filename="Legibel-calendar-"+IntegerToString((long)server_now)+".csv";
   int handle=FileOpen(filename,FILE_WRITE|FILE_CSV|FILE_ANSI,',',CP_UTF8);
   if(handle==INVALID_HANDLE)
   {
      Print("Legibel calendar probe failed: file unavailable ",GetLastError());
      return;
   }
   FileWrite(handle,"currency","value_id","event_id","scheduled_server",
             "name","importance","time_mode","captured_server","status","error");
   string currencies[]={"EUR","USD"};
   int total=0;
   bool complete=true;
   for(int c=0;c<ArraySize(currencies);c++)
   {
      MqlCalendarValue values[];
      ResetLastError();
      int count=CalendarValueHistory(values,server_now-3600,server_now+86400,
                                    NULL,currencies[c]);
      int error=GetLastError();
      if(count<0 || error!=0)
      {
         complete=false;
         FileWrite(handle,currencies[c],"","","","","","",
                   TimeToString(server_now,TIME_DATE|TIME_SECONDS),"QUERY_FAILED",error);
         continue;
      }
      FileWrite(handle,currencies[c],"","","","","","",
                TimeToString(server_now,TIME_DATE|TIME_SECONDS),"QUERY_COMPLETE",0);
      for(int i=0;i<count;i++)
      {
         MqlCalendarEvent event;
         ResetLastError();
         if(!CalendarEventById(values[i].event_id,event))
         {
            complete=false;
            FileWrite(handle,currencies[c],values[i].id,values[i].event_id,
                      TimeToString(values[i].time,TIME_DATE|TIME_SECONDS),"","","",
                      TimeToString(server_now,TIME_DATE|TIME_SECONDS),"EVENT_FAILED",GetLastError());
            continue;
         }
         FileWrite(handle,currencies[c],values[i].id,values[i].event_id,
                   TimeToString(values[i].time,TIME_DATE|TIME_SECONDS),event.name,
                   (int)event.importance,(int)event.time_mode,
                   TimeToString(server_now,TIME_DATE|TIME_SECONDS),"EVENT",0);
         total++;
      }
   }
   FileFlush(handle);
   FileClose(handle);
   Print("Legibel calendar probe saved ",filename," events=",total,
         " queries_complete=",complete,". Times use broker server timezone.");
}

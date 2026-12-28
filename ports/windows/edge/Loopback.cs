// Only the fixed files extracted after the preview hash check are visible.
using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Text;
using System.Threading;

public sealed class GlassloomLoopback : IDisposable {
    readonly TcpListener listener = new TcpListener(IPAddress.Loopback, 0);
    readonly Dictionary<string,byte[]> files = new Dictionary<string,byte[]>();
    readonly Dictionary<string,string> types = new Dictionary<string,string> {
        {".html","text/html"},{".js","text/javascript"},{".mjs","text/javascript"},
        {".css","text/css"},{".wgsl","text/plain"}
    };
    public int Port { get; private set; }
    public GlassloomLoopback(string root) {
        root = Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar);
        foreach (var file in Directory.GetFiles(root,"*",SearchOption.AllDirectories)) {
            if (!types.ContainsKey(Path.GetExtension(file))) continue;
            var path = file.Substring(root.Length).Replace('\\','/');
            files[path] = File.ReadAllBytes(file);
        }
        listener.Start();
        Port = ((IPEndPoint)listener.LocalEndpoint).Port;
        var worker = new Thread(AcceptClients);
        worker.IsBackground = true;
        worker.Start();
    }
    void AcceptClients() {
        try {
            for (;;) {
                TcpClient client = listener.AcceptTcpClient();
                ThreadPool.QueueUserWorkItem(Serve, client);
            }
        } catch (SocketException) {} catch (ObjectDisposedException) {} catch (InvalidOperationException) {}
    }
    void Serve(object state) {
        try {
            using (var client = (TcpClient)state) {
                client.ReceiveTimeout = client.SendTimeout = 5000;
                var stream=client.GetStream();
                var request=new StreamReader(stream,Encoding.ASCII);
                var first=request.ReadLine();
                if(first==null || !first.StartsWith("GET /"))return;
                bool loopback=false;
                for(int i=0;i<80;i++) {
                    var header=request.ReadLine();
                    if(String.IsNullOrEmpty(header))break;
                    if(header.Equals("Host: 127.0.0.1:"+Port,StringComparison.OrdinalIgnoreCase))loopback=true;
                }
                if(!loopback)return;
                var path=first.Split(' ')[1].Split('?')[0];
                byte[] body;
                var found=files.TryGetValue(path,out body);
                var mime=found ? types[Path.GetExtension(path)] : "text/plain";
                if(!found)body=new byte[0];
                var headers=Encoding.ASCII.GetBytes("HTTP/1.1 "+(found?"200 OK":"404 Not Found")+
                    "\r\nContent-Type: "+mime+"; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: "+body.Length+"\r\n\r\n");
                stream.Write(headers,0,headers.Length);
                stream.Write(body,0,body.Length);
            }
        } catch (Exception) { /* A disconnected Edge preflight is harmless. */ }
    }
    public void Dispose() {listener.Stop();}
}

public sealed class GlassloomDevTools : IDisposable {
    readonly ClientWebSocket client = new ClientWebSocket();
    readonly byte[] chunk = new byte[32768];
    public int Exceptions {get; private set;}
    public GlassloomDevTools(string endpoint) {
        var uri = new Uri(endpoint);
        if(uri.Scheme!="ws" || uri.Host!="127.0.0.1" || !uri.AbsolutePath.StartsWith("/devtools/page/"))
            throw new ArgumentException("Expected a loopback Edge page");
        client.Options.Proxy = null;
        using (var limit = new CancellationTokenSource(10000))
            client.ConnectAsync(uri,limit.Token).GetAwaiter().GetResult();
    }
    public string Request(string json) {
        using (var limit = new CancellationTokenSource(45000)) {
            var bytes = new ArraySegment<byte>(Encoding.UTF8.GetBytes(json));
            client.SendAsync(bytes,WebSocketMessageType.Text,true,limit.Token).GetAwaiter().GetResult();
            for (;;) {
                using (var buffer = new MemoryStream()) {
                    WebSocketReceiveResult part;
                    do {
                        part=client.ReceiveAsync(new ArraySegment<byte>(chunk),limit.Token).GetAwaiter().GetResult();
                        if(part.MessageType!=WebSocketMessageType.Text || buffer.Length>4000000)
                            throw new IOException("Unexpected Edge message");
                        buffer.Write(chunk,0,part.Count);
                    } while (!part.EndOfMessage);
                    var reply = Encoding.UTF8.GetString(buffer.ToArray());
                    if(reply.StartsWith("{\"id\":"))return reply;
                    if(reply.StartsWith("{\"method\":\"Runtime.exceptionThrown\""))Exceptions++;
                }
            }
        }
    }
    public void Dispose() {client.Dispose();}
}

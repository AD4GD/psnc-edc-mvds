TEMPLATE = """
<html>
  <head>
    <style>
      body { font-family: Arial, sans-serif; color: #222; background: #f8f8f8; }
      .container {
        background: #fff;
        margin: 40px auto;
        padding: 32px 36px;
        max-width: 520px;
        border-radius: 8px;
        box-shadow: 0 4px 18px rgba(0,0,0,0.09);
      }
      .title { color: #1a73e8; font-size: 22px; margin-bottom: 14px; }
      .credentials-box {
        background: #f0f4ff;
        border: 1px solid #c8d6f0;
        border-radius: 6px;
        padding: 16px 20px;
        margin: 18px 0;
        word-break: break-all;
      }
      .credentials-box p { margin: 4px 0; }
      .credentials-box .label { color: #555; font-size: 13px; }
      .credentials-box .value { font-weight: bold; font-size: 15px; color: #111; }
      .cta {
        display: inline-block;
        background: #1a73e8;
        color: #fff !important;
        text-decoration: none;
        padding: 10px 18px;
        border-radius: 5px;
        font-weight: bold;
        font-size: 14px;
      }
    </style>
  </head>
  <body>
    <div class="container">
      <div class="title">Your virtual connector credentials</div>
      <p>Dear {{ participant_name }},</p>
      <p>You have been registered in the data space's virtual connector. Use the credentials below to obtain access tokens for your connector participant context.</p>

      <div class="credentials-box">
        <p><span class="label">Connector username:</span></p>
        <p><span class="value">{{ connector_username }}</span></p>
        <p><span class="label">Temporary password:</span></p>
        <p><span class="value">{{ connector_password }}</span></p>
        <p><span class="label">DID:</span></p>
        <p><span class="value">{{ did }}</span></p>
        <p><span class="label">Participant context id:</span></p>
        <p><span class="value">{{ participant_context_id }}</span></p>
        {% if dashboard_url %}
        <p><span class="label">Connector dashboard:</span></p>
        <p><span class="value"><a href="{{ dashboard_url }}">{{ dashboard_url }}</a></span></p>
        {% endif %}
      </div>

      <p style="margin-top:18px;font-size:14px;"><strong>The password above is temporary.</strong> Sign in once with it and you will be asked to choose a permanent password straight away. Until you do, these credentials will not issue connector tokens.</p>
      {% if dashboard_url %}
      <p style="margin:16px 0;"><a class="cta" href="{{ dashboard_url }}">Sign in and set my password</a></p>
      <p style="color:#888;font-size:12px;word-break:break-all;">If the button does not work, open: {{ dashboard_url }}</p>
      {% endif %}

      <p style="color:#c00;margin-top:18px;font-size:13px;">⚠️ Keep the password you choose safe - it is never shown in the portal. If you lose it, offboard and register again to get new credentials.</p>
      <p style="color:#888;margin-top:12px;font-size:13px;">If you have any questions, just reply to this email.</p>
    </div>
  </body>
</html>
"""

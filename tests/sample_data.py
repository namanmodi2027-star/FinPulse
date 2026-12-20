"""Small AMFI-format samples, including deliberately broken lines."""

DAILY = (
    "﻿Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date\r\n"
    " \r\n"
    "Open Ended Schemes(Equity Scheme - Large Cap Fund)\r\n"
    " \r\n"
    "Axis Mutual Fund\r\n"
    " \r\n"
    "120465;INF846K01DP8;-;Axis Bluechip Fund;Direct Plan;Growth Option;61.2300;18-Dec-2026\r\n"
    "120466;INF846K01DQ6;INF846K01DR4;Axis Bluechip Fund;Direct Plan;IDCW Option;N.A.;18-Dec-2026\r\n"
    "120467;INF846K01DS2;-;Axis Bluechip Fund;Regular Plan;Growth Option;-5.10;18-Dec-2026\r\n"
    "120468;INF846K01DT0;-;Axis Bluechip Fund;Regular Plan;Growth Option;abc;18-Dec-2026\r\n"
    "120469;INF846K01DU8;-;Axis Bluechip Fund;Regular Plan;Growth Option;12.5\r\n"
    "XYZ;INF846K01DV6;-;Broken Code Fund;Direct Plan;Growth;10.0;18-Dec-2026\r\n"
    "120470;INF846K01DW4;-;Bad Date Fund;Direct Plan;Growth;10.0;2026-12-18\r\n"
    "\r\n"
    "Close Ended Schemes ( Debt Scheme - FMP )\r\n"
    "HDFC Mutual Fund\r\n"
    "100001;-;-;HDFC FMP 1100D;;;1,012.75;02-Jul-2018\r\n"
    "100002;INF179K01XX1;-;HDFC Top 100 Fund;Direct Plan;Growth;1100.5;18-Dec-2026\r\n"
    "100002;INF179K01XX1;-;HDFC Top 100 Fund;Direct Plan;Growth;1101.0;18-Dec-2026\r\n"
)

HISTORY = (
    "Scheme Code;Scheme Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date\r\n"
    "\r\n"
    "Open Ended Schemes ( Equity Scheme - Multi Cap Fund )\r\n"
    "\r\n"
    "Aditya Birla Sun Life Mutual Fund\r\n"
    "148921;Aditya Birla Sun Life Multi-Cap Fund;Direct Plan;GROWTH;INF209KB1Y49;;23.60;01-Dec-2026\r\n"
    "148921;Aditya Birla Sun Life Multi-Cap Fund;Direct Plan;GROWTH;INF209KB1Y49;;23.46;02-Dec-2026\r\n"
)

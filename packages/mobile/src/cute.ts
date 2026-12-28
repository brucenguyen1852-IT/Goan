import { getLang } from "./i18n";
import { accountId } from "./session";

type Line = readonly [vi: string, en: string];

export function mine(lines: readonly Line[], seed = accountId() ?? "", now = new Date()): string {
  let h = 7;
  for (const c of `${seed}|${now.getFullYear()}-${now.getMonth()}-${now.getDate()}`) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0;
  h ^= h >>> 15;
  const [vi, en] = lines[(h >>> 0) % lines.length]!;
  return getLang() === "en" ? en : vi;
}

export const HELLO = {
  morning: [["Chào buổi sáng", "Good morning"], ["Sáng vui nha", "Happy morning"], ["Ngày mới tới rồi nè", "A new day is here"], ["Sáng nay cười xinh nha", "Smile this morning"], ["Dậy rồi hả bạn ơi", "Up already?"]],
  noon: [["Chào buổi trưa", "Good day"], ["Trưa rồi, ăn cơm chưa", "Had lunch yet?"], ["Trưa vui nha", "Happy lunchtime"], ["Nhớ ăn trưa nha", "Do have lunch"], ["Trưa rồi nè bạn ơi", "Noon already"]],
  afternoon: [["Chào buổi chiều", "Good afternoon"], ["Chiều vui nha", "Happy afternoon"], ["Chiều rồi nè bạn ơi", "Afternoon already"], ["Sắp hết ngày rồi nè", "Almost done today"], ["Chiều nay đi đâu nè", "Where to today?"]],
  night: [["Chào buổi tối", "Good evening"], ["Tối vui nha", "Happy evening"], ["Tối nay đi đâu nè", "Where to tonight?"], ["Tối rồi nè bạn ơi", "Evening already"], ["Tối an lành nha", "Have a calm evening"]],
} satisfies Record<string, readonly Line[]>;

export const THANKS: readonly Line[] = [
  ["Cảm ơn bạn đã đánh giá", "Thanks for your rating"],
  ["Cảm ơn bạn nhiều nha!", "Thank you so much!"],
  ["GoAn nhận được rồi, thương lắm!", "Got it, that means a lot!"],
  ["Hẹn gặp bạn chuyến sau nha!", "See you next trip!"],
  ["Bạn dễ thương ghê, cảm ơn nha!", "You are lovely, thank you!"],
];

export const TRIP_DONE: readonly Line[] = [
  ["Cảm ơn bạn đã đưa khách về an toàn!", "Thank you for getting them home safely!"],
  ["Xong rồi! Cảm ơn bạn nhiều nha.", "All done! Thank you so much."],
  ["Chuyến đẹp ghê, cảm ơn bạn nha!", "Lovely trip, thank you!"],
  ["Khách về tới nhà rồi, cảm ơn bạn!", "They are home, thanks to you!"],
  ["Giỏi quá! Nghỉ chút rồi chạy tiếp nha.", "Great job! Take a breather, then carry on."],
];

export const HI: readonly Line[] = [
  ["Xin chào {0}!", "Hello {0}!"],
  ["{0} ơi, chào bạn nha!", "Hey {0}, good to see you!"],
  ["A, {0} đây rồi!", "Ah, there you are, {0}!"],
  ["Gặp lại {0} vui ghê!", "So nice to see you again, {0}!"],
];

export const NEW_RIDER: readonly Line[] = [
  ["Chào bạn mới nha!", "Hello, new friend!"],
  ["Rất vui được gặp bạn!", "So nice to meet you!"],
  ["GoAn chờ bạn nãy giờ nè!", "GoAn has been waiting for you!"],
  ["Mình làm quen nha!", "Let us get to know you!"],
];

export const NEW_DRIVER: readonly Line[] = [
  ["Chào GOANer tương lai!", "Hello, future GOANer!"],
  ["Rất vui được gặp bạn!", "So nice to meet you!"],
  ["Nhà GoAn có thêm bạn rồi!", "The GoAn family is growing!"],
  ["Mình cùng lên đường nha!", "Let us hit the road!"],
];

type Care = "storm" | "rain" | "fog" | "drizzle" | "wind" | "scorch" | "soon" | "cold" | "late" | "hot" | "nice";

export const CARE: Record<"rider" | "driver", Record<Care, readonly Line[]>> = {
  rider: {
    storm: [
      ["Đang có dông đó bạn ơi. Đứng chỗ có mái che, tránh xa gốc cây nha.", "There is a thunderstorm. Wait under a roof, away from trees."],
      ["Trời đang nổi dông. Bạn vào trong nhà chờ xe, đừng đứng dưới cây nha.", "A storm is on. Wait indoors, not under a tree."],
      ["Sấm chớp ngoài kia rồi. Bạn ở yên chỗ có mái, tránh cây to giúp GoAn nha.", "Thunder outside. Stay under a roof and away from big trees."],
      ["Dông tới rồi nè. Đừng vội ra đường, chờ trong chỗ có mái cho an toàn nha.", "The storm is here. No rush, wait somewhere covered."],
    ],
    rain: [
      ["Mưa rồi nè, đường trơn đó. Nhớ cầm ô khi ra xe nha.", "It is raining and slippery. Take an umbrella to the car."],
      ["Ông trời đang khóc nhè. Bạn mang ô kẻo ướt nha.", "The sky is having a cry. Take an umbrella."],
      ["Mưa thế này dễ ốm lắm. Che ô rồi hẵng ra xe nha.", "Easy to catch a cold in this. Use an umbrella to the car."],
      ["Đường đang ướt, đi từng bước thôi nha. Đừng quên ô.", "The ground is wet, step carefully. Mind your umbrella."],
    ],
    fog: [
      ["Sương mù giăng kín rồi. Chuyến đi chậm một chút cho an toàn nha.", "Thick fog. The trip may be a little slower, to be safe."],
      ["Ngoài kia mờ mờ ảo ảo. Tài xế sẽ đi chậm, bạn thông cảm nha.", "It is misty out. The driver will go slowly, thanks for understanding."],
      ["Sương nhiều, nhìn không xa đâu. Mình đi thong thả nha.", "Fog cuts visibility. Let us take it easy."],
    ],
    drizzle: [
      ["Mưa lất phất nè. Cầm theo ô cho chắc nha.", "A light drizzle. Take an umbrella to be sure."],
      ["Mưa bay bay đẹp ghê, mà ướt tóc đó. Mang ô nha.", "Pretty drizzle, but it wets your hair. Bring an umbrella."],
      ["Mưa nhỏ xíu cũng dễ cảm lắm. Che ô nha bạn ơi.", "Even light rain can give you a cold. Use an umbrella."],
    ],
    wind: [
      ["Gió mạnh lắm nè. Giữ chắc cửa khi lên xuống xe nha.", "It is very windy. Hold the car door firmly."],
      ["Gió đang nghịch lắm. Mở cửa xe nhớ giữ tay nha.", "The wind is playful today. Hold on to the door."],
      ["Giữ nón, giữ tóc và giữ luôn cửa xe nha, gió to đó.", "Hold your hat, your hair and the car door. Strong wind."],
    ],
    scorch: [
      ["Nắng gắt quá trời. Uống nước và đội mũ nha bạn ơi.", "Fierce sun. Drink water and wear a hat."],
      ["Nắng muốn tan chảy luôn. Tìm bóng mát chờ xe nha.", "Melting weather. Wait for the car in the shade."],
      ["Ra đường nhớ mũ, nhớ nước. Đừng để bị say nắng nha.", "Hat and water when you go out. Avoid heatstroke."],
      ["Trời nóng như rang. Bạn uống miếng nước đi nè.", "It is roasting. Have some water."],
    ],
    soon: [
      ["Lát nữa có thể mưa đó. Bỏ sẵn cái ô vào túi nha.", "It may rain later. Pop an umbrella in your bag."],
      ["Mây đang rủ nhau kéo tới. Mang ô theo cho chắc nha.", "Clouds are gathering. Take an umbrella just in case."],
      ["Vài giờ nữa có thể mưa. GoAn nhắc trước cho bạn khỏi ướt nè.", "Rain is possible in a few hours. A little heads-up from GoAn."],
    ],
    cold: [
      ["Trời lạnh rồi nè. Khoác thêm áo ấm nha.", "It is chilly. Put on a warm layer."],
      ["Lạnh ghê ha. Mặc ấm vào, đừng để bị cảm nha.", "Brr. Dress warmly and do not catch a cold."],
      ["Hôm nay hợp để mặc áo ấm. Ra ngoài nhớ mang theo nha.", "A good day for a jacket. Take one with you."],
    ],
    late: [
      ["Khuya rồi nè. Có uống chút gì thì để GoAn lái xe đưa bạn về nha.", "It is late. If you have had a drink, let GoAn drive you home."],
      ["Ở nhà có người đang chờ đó. Đã uống thì đừng cầm lái, gọi GoAn nha.", "Someone is waiting at home. If you drank, do not drive, call GoAn."],
      ["Vui đủ rồi thì mình về thôi. Đã uống thì để GoAn cầm lái cho nha.", "Had your fun? Time to go home. If you drank, let GoAn drive."],
      ["Đêm rồi, ngủ sớm cho khoẻ nha. Đã uống thì nhờ GoAn lái về.", "It is night, rest well. If you drank, let GoAn drive you."],
    ],
    hot: [
      ["Trời nóng nè. Uống nước đều đều nha bạn ơi.", "It is hot. Keep drinking water."],
      ["Nóng vầy phải thêm ly nước mát thôi. Nhớ uống đủ nước nha.", "This heat calls for a cool drink. Stay hydrated."],
      ["Hôm nay hơi nóng. Bạn mang theo chai nước nha.", "A bit hot today. Take a bottle of water."],
    ],
    nice: [
      ["Trời dễ chịu ghê. Chúc bạn đi đường thong thả nha.", "Lovely weather. Have an easy trip."],
      ["Trời đẹp như bạn vậy đó. Đi đâu cũng vui nha.", "The weather is as lovely as you. Enjoy your trip."],
      ["Hôm nay trời chiều lòng người. Chúc bạn một ngày nhẹ nhàng.", "The sky is being kind today. Have a gentle day."],
      ["Trời mát, lòng vui. GoAn chúc bạn bình an nha.", "Mild weather, happy heart. Travel safely."],
      ["Thời tiết xinh xắn quá. Cần đi đâu cứ gọi GoAn nha.", "Such pretty weather. Call GoAn whenever you need a driver."],
    ],
  },
  driver: {
    storm: [
      ["Đang có dông. Bạn tìm chỗ trú an toàn, ngớt rồi hẵng đi nha.", "Thunderstorm. Take shelter and go when it eases."],
      ["Dông lớn đó. Chuyến có thể chờ, bạn an toàn trước nha.", "Big storm. Trips can wait, your safety comes first."],
      ["Sấm chớp rồi. Tấp vào chỗ có mái, tránh cây to nha.", "Lightning. Pull in under a roof, away from big trees."],
    ],
    rain: [
      ["Mưa rồi, đường trơn. Giữ khoảng cách và mặc áo mưa nha.", "Rain and slick roads. Keep your distance and wear a raincoat."],
      ["Đường ướt nè. Đi chậm chút, về nhà còn có người chờ nha.", "Wet roads. Slow down, someone is waiting at home."],
      ["Mưa vầy phanh sớm hơn nha. Nhớ mặc áo mưa kẻo cảm.", "Brake earlier in this rain, and wear a raincoat."],
    ],
    fog: [
      ["Sương mù đó. Bật đèn chiếu gần và đi chậm lại nha.", "Fog. Use low beams and slow down."],
      ["Đường mờ quá. Đèn chiếu gần, chân ga nhẹ thôi nha.", "Hazy road. Low beams on, easy on the gas."],
      ["Nhìn không xa đâu. Đi từ từ, bật đèn chiếu gần nha.", "You cannot see far. Go slowly with low beams."],
    ],
    drizzle: [
      ["Mưa phùn làm đường trơn đó. Phanh sớm một chút nha.", "Drizzle makes roads slick. Brake a little earlier."],
      ["Mưa nhỏ mà trơn lắm nha. Đi nhẹ, phanh sớm cho chắc.", "Light rain, slippery road. Drive gently and brake early."],
      ["Mưa bay thôi mà đừng chủ quan nha. Giữ khoảng cách nè.", "Just drizzle, but stay careful. Keep your distance."],
    ],
    wind: [
      ["Gió mạnh đó. Chắc tay lái khi qua cầu nha.", "Strong wind. Hold the wheel firmly on bridges."],
      ["Gió trên cầu to lắm. Giữ vô lăng bằng hai tay nha.", "It is gusty on the bridges. Both hands on the wheel."],
      ["Hôm nay gió nghịch. Qua cầu đi chậm, giữ chắc tay lái nha.", "Playful wind today. Cross bridges slowly with a firm grip."],
    ],
    scorch: [
      ["Nắng gắt quá. Uống nước, nghỉ bóng râm giữa các chuyến nha.", "Fierce sun. Drink water and rest in the shade between trips."],
      ["Nắng cháy da luôn. Trú mát một chút rồi chạy tiếp nha.", "Scorching sun. Cool off a bit, then carry on."],
      ["Đừng cố quá nha. Uống nước, tránh nắng rồi mình chạy tiếp.", "Do not push too hard. Water, shade, then keep going."],
    ],
    soon: [
      ["Lát nữa có thể mưa. Để sẵn áo mưa nha.", "It may rain later. Keep a raincoat ready."],
      ["Mây đang kéo tới kìa. Áo mưa mang theo chưa bạn ơi?", "Clouds are coming. Got your raincoat?"],
      ["Vài giờ nữa có thể mưa. Chuẩn bị áo mưa trước cho khoẻ nha.", "Rain is possible in a few hours. Get your raincoat ready."],
    ],
    cold: [
      ["Trời lạnh nè. Mặc ấm khi đi đón khách nha.", "It is cold. Dress warmly for pickups."],
      ["Lạnh rồi đó. Thêm cái áo khoác nữa nha bạn ơi.", "Getting cold. Add a jacket."],
      ["Giữ ấm tay để cầm lái cho chắc nha.", "Keep your hands warm for a steady grip."],
    ],
    late: [
      ["Khuya rồi. Buồn ngủ thì nghỉ một chút rồi hẵng nhận chuyến nha.", "It is late. If you are sleepy, rest before taking a trip."],
      ["Mắt díp lại là phải nghỉ liền nha. Chuyến sau vẫn còn đó.", "Heavy eyes mean it is time to rest. There will be other trips."],
      ["Đêm nay vất vả rồi. Mệt thì nghỉ, đừng ráng lái nha.", "It has been a long night. If you are tired, stop driving."],
      ["Đêm dài lắm. Buồn ngủ thì dừng lại nghỉ, an toàn là trên hết nha.", "It is a long night. Stop and rest if sleepy, safety first."],
    ],
    hot: [
      ["Trời nóng đó. Nhớ mang theo nước uống nha.", "It is hot. Bring drinking water."],
      ["Nóng ghê ha. Làm ngụm nước rồi chạy tiếp nha.", "So hot. Have a sip of water, then carry on."],
      ["Chai nước đầy chưa bạn ơi? Hôm nay nóng đó nha.", "Is your bottle full? It is hot today."],
    ],
    nice: [
      ["Trời dễ chịu ghê. Chúc bạn một ca thuận lợi nha.", "Lovely weather. Have a smooth shift."],
      ["Trời đẹp, đường êm. Lái an toàn nha bạn ơi.", "Fine sky, easy road. Drive safely."],
      ["Chúc GOANer hôm nay gặp toàn khách dễ thương nha.", "May every rider be lovely today, GOANer."],
      ["Trời mát rồi nè. Chạy vui, về nhà bình an nha.", "Nice and cool. Enjoy your shift and get home safe."],
      ["Hôm nay trời thương mình ghê. Cố lên GOANer ơi!", "The sky is on our side today. Go, GOANer!"],
    ],
  },
};
